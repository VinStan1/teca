import http.client
import json
import socket
import ssl
import time
from urllib.parse import urlencode

from fastapi.testclient import TestClient
import pytest

from app import main
from app.db import MODE
from app.lan import Network, COOKIE


@pytest.fixture
def local(tmp_path, monkeypatch):
    assert MODE == "test"
    lan = Network("192.168.77.42", tmp_path)
    monkeypatch.setattr(main, "network", lan)
    with TestClient(
        main.api, base_url="http://127.0.0.1", headers={"X-Teca": "test"}
    ) as client:
        yield client, lan
    if lan.thread:
        lan.thread.join(timeout=5)


def request(lan, method, path, body=None, cookie="", **headers):
    # Connect to the test process only. Validate the real certificate and SAN.
    ctx = ssl.create_default_context(cafile=str(lan.home / "root.crt"))
    conn = http.client.HTTPSConnection(lan.ip, 8743, context=ctx, timeout=5)
    conn.sock = ctx.wrap_socket(
        socket.create_connection(("127.0.0.1", 8443), timeout=5), server_hostname=lan.ip
    )
    if body is not None and not isinstance(body, str):
        body = json.dumps(body)
        headers["Content-Type"] = "application/json"
    headers.setdefault("Origin", lan.url)
    headers.setdefault("X-Teca", "test")
    headers["Cookie"] = cookie
    try:
        conn.request(method, path, body=body, headers=headers)
        r = conn.getresponse()
        return r.status, r.read(), r.headers
    finally:
        conn.close()


def login(lan, password="only-for-testing"):
    return request(
        lan,
        "POST",
        "/api/v1/session",
        urlencode({"password": password}),
        **{"Content-Type": "application/x-www-form-urlencoded"},
    )


def test_external_link_and_qr_only_show_public_login(local):
    client, lan = local
    result = client.post(
        "/api/v1/lan", json={"mode": "read", "password": "only-for-testing"}
    )
    assert result.status_code == 200
    cookie = login(lan)[2]["Set-Cookie"].split(";")[0]
    cross = {
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Dest": "document",
    }
    for metadata in (cross, {**cross, "Origin": "null"}, {"Origin": "null"}):
        code, html, headers = request(lan, "GET", "/", cookie=cookie, **metadata)
        assert code == 200 and b'name="password"' in html
        assert headers["Cache-Control"] == "no-store"
        assert "Set-Cookie" not in headers
    for path in ("/api/v1/summary", "/api/v1/media/1/file", "/scheda/1"):
        assert request(lan, "GET", path, cookie=cookie, **cross)[0] == 403
    for other in (
        {"Host": "localhost"},
        {"Sec-Fetch-Dest": "iframe"},
        {"Sec-Fetch-Mode": "cors"},
    ):
        assert request(lan, "GET", "/", **{**cross, **other})[0] == 403
    for path in ("/", "/api/v1/session", "/api/v1/logout", "/api/v1/action"):
        assert request(lan, "POST", path, cookie=cookie, **cross)[0] == 403
    assert client.get("/", headers=cross).status_code == 403
    assert request(lan, "GET", "/api/v1/summary", cookie=cookie)[0] == 200


def test_lan_listener_permissions_and_revocation(local):
    client, lan = local
    assert client.get("/api/v1/summary").json()["access"] == "local"
    assert client.get("/api/v1/lan").json()["mode"] == "off"
    assert client.post("/api/v1/lan", json={"mode": "write"}).status_code == 422
    assert (
        client.post(
            "/api/v1/lan", json={"mode": "read", "password": "only-for-testing"}
        ).status_code
        == 200
    )
    assert "only-for-testing" not in lan.file.read_text()
    assert client.get("/api/v1/lan/qr").content.startswith(b"\x89PNG")
    assert b"BEGIN CERTIFICATE" in client.get("/api/v1/lan/root.crt").content
    assert b"password" in request(lan, "GET", "/")[1]
    for path in (
        "/api/v1/summary",
        "/api/v1/items",
        "/api/v1/media/1/file",
        "/api/v1/analytics",
    ):
        assert request(lan, "GET", path)[0] == 401
    assert request(lan, "GET", "/api/v1/summary", Host="localhost")[0] == 403
    assert login(lan, "incorrect")[0] == 401
    code, _, headers = login(lan)
    assert code == 303
    line = headers["Set-Cookie"]
    assert all(
        attr in line for attr in (COOKIE, "HttpOnly", "Secure", "SameSite=strict")
    )
    cookie = line.split(";")[0]

    def get(path):
        return request(lan, "GET", "/api/v1/" + path, cookie=cookie)

    def post(path, payload=None, **headers):
        return request(
            lan, "POST", "/api/v1/" + path, payload or {}, cookie=cookie, **headers
        )[0]

    assert json.loads(get("summary")[1])["access"] == "read"
    for path in (
        "action",
        "upload/1",
        "jobs",
        "series/apply",
        "series/undo",
        "lan",
        "items/1/prices",
    ):
        assert post(path) == 403
    assert client.post("/api/v1/lan", json={"mode": "write"}).status_code == 200
    assert get("summary")[0] == 401
    cookie = login(lan)[2]["Set-Cookie"].split(";")[0]
    assert json.loads(get("summary")[1])["access"] == "write"
    assert get("items")[2]["Cache-Control"] == "no-store"
    for path in ("lan", "lan/qr", "lan/root.crt", "jobs", "storage", "analysis"):
        assert get(path)[0] == 403
    assert post("lan", {"mode": "off"}) == 403
    assert post("action", {"action": "switch"}) == 403
    assert post("jobs", {"action": "backup"}) == 403
    change = {"action": "save", "data": {"kind": "book", "title": "LAN example"}}
    assert post("action", change, Origin="https://invalid.example") == 403
    assert post("action", change, **{"X-Teca": "invalid"}) == 409
    assert post("action", change) == 200
    assert post("logout") == 204
    assert get("summary")[0] == 401
    cookie = login(lan)[2]["Set-Cookie"].split(";")[0]
    assert (
        client.post(
            "/api/v1/lan", json={"mode": "read", "password": "updated-test"}
        ).status_code
        == 200
    )
    assert post("action", change) == 401
    assert login(lan)[0] == 401
    assert login(lan, "updated-test")[0] == 303
    assert client.post("/api/v1/lan", json={"mode": "off"}).status_code == 200
    lan.thread.join(timeout=4)
    assert not lan.thread.is_alive()
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/lan/qr").status_code == 422


def test_lan_restart_and_limit(local):
    client, lan = local
    assert (
        client.post(
            "/api/v1/lan", json={"mode": "read", "password": "only-for-testing"}
        ).status_code
        == 200
    )
    root = client.get("/api/v1/lan/root.crt").content
    cookie = login(lan)[2]["Set-Cookie"].split(";")[0]
    lan.stop()
    lan.thread.join(timeout=5)
    lan.init(main.api)
    assert client.get("/api/v1/lan/root.crt").content == root
    assert request(lan, "GET", "/api/v1/items", cookie=cookie)[0] == 401
    assert login(lan)[0] == 303
    lan.attempts = [time.monotonic()] * 6
    assert login(lan)[0] == 429
    assert not Network("127.0.0.1", lan.home).ready
    assert not Network("8.8.8.8", lan.home).ready
    moved = Network("192.168.77.43", lan.home)
    moved.init(main.api)
    assert moved.mode == "off"
