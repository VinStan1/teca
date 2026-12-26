"""Second, TLS-only listener. Sessions and credentials are independent of backups."""

import hashlib
import hmac
import io
import ipaddress
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
from typing import Literal

import qrcode
import uvicorn
from fastapi import HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, SecretStr

from .catalog import check
from .db import put, read

COOKIE = "__Host-teca"
SESSION_TTL = 12 * 3600
LOGIN = Path(__file__).with_name("login.html").read_text(encoding="utf-8")
PRIVATE = tuple(
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["off", "read", "write"]
    password: SecretStr | None = None


def derive(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 600_000
    ).hex()


def certificates(folder, ip):
    """Use a private CA specific to this installation. Never serve either key."""

    def openssl(*args, optional=False):
        result = subprocess.run(
            ["openssl", *args],
            cwd=folder,
            timeout=15,
            capture_output=True,
            check=not optional,
        )
        return result.returncode == 0

    if not (folder / "root.crt").exists():
        openssl(
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-noenc",
            "-keyout",
            "root.key",
            "-out",
            "root.crt",
            "-days",
            "3650",
            "-subj",
            "/CN=Teca LAN " + secrets.token_hex(4),
            "-addext",
            "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
        )
    if (
        (folder / "server.key").exists()
        and (folder / "server.crt").exists()
        and (
            openssl(
                "verify",
                "-CAfile",
                "root.crt",
                "-verify_ip",
                ip,
                "server.crt",
                optional=True,
            )
            and openssl(
                "x509",
                "-in",
                "server.crt",
                "-checkend",
                "2592000",
                "-noout",
                optional=True,
            )
        )
    ):
        return
    (folder / "extensions").write_text(
        "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
        f"extendedKeyUsage=serverAuth\nsubjectAltName=IP:{ip}\n"
    )
    openssl(
        "req",
        "-new",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:prime256v1",
        "-noenc",
        "-keyout",
        "server.key",
        "-out",
        "server.csr",
        "-subj",
        "/CN=" + ip,
    )
    openssl(
        "x509",
        "-req",
        "-in",
        "server.csr",
        "-CA",
        "root.crt",
        "-CAkey",
        "root.key",
        "-out",
        "server.crt",
        "-days",
        "180",
        "-extfile",
        "extensions",
    )


class Network:
    def __init__(self, ip, folder):
        self.home = Path(folder)
        self.file = self.home / "access.json"
        self.ready = bool(folder) and any(
            ipaddress.ip_address(ip) in subnet for subnet in PRIVATE
        )
        self.ip = ip
        self.host = f"{ip}:8743"
        self.url = "https://" + self.host
        self.sessions = {}
        self.attempts = []
        self.lock = threading.RLock()
        self.thread = None
        self.server = None
        self.config = {}
        self.mode = "off"
        self.error = ""

    def init(self, app):
        if not self.ready:
            return
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.config = read(self.file, {})
        if (
            self.config.get("ip") == self.ip
            and self.config.get("mode") in ("read", "write")
            and self.config.get("hash")
        ):
            try:
                self.start(app)
                self.mode = self.config["mode"]
            except (OSError, ValueError, subprocess.SubprocessError):
                self.error = (
                    "HTTPS non disponibile. Riprova ad attivare la rete dal PC."
                )

    def start(self, app):
        if self.thread and self.thread.is_alive():
            check(
                self.server.started and not self.server.should_exit,
                "Arresto in corso. Riprova fra poco.",
            )
            return
        certificates(self.home, self.ip)

        async def remote(scope, receive, send):
            # The listener determines authorization, never a forwarded header.
            scope["teca_lan"] = True
            await app(scope, receive, send)

        config = uvicorn.Config(
            remote,
            host="0.0.0.0",
            port=8443,
            lifespan="off",
            proxy_headers=False,
            access_log=False,
            ws="none",
            timeout_graceful_shutdown=3,
            ssl_certfile=str(self.home / "server.crt"),
            ssl_keyfile=str(self.home / "server.key"),
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(
            target=self.server.run, name="teca-https", daemon=True
        )
        self.thread.start()
        for _ in range(100):
            if self.server.started or not self.thread.is_alive():
                break
            time.sleep(0.025)
        if not self.server.started:
            self.server.should_exit = True
            raise ValueError(
                "Avvio HTTPS non riuscito. Verifica la porta e il certificato."
            )

    def stop(self):
        self.mode = "off"
        self.sessions.clear()
        if self.server:
            self.server.should_exit = True

    def status(self):
        with self.lock:
            return {
                "available": self.ready,
                "mode": self.mode,
                "configured": bool(self.config.get("hash")),
                "url": self.url if self.ready else "",
                "error": self.error,
            }

    def configure(self, app, body):
        check(self.ready, "Avvia Teca su una rete privata configurata.")
        with self.lock:
            cfg = {**self.config, "mode": body.mode, "ip": self.ip}
            if body.password is not None:
                password = body.password.get_secret_value()
                check(8 <= len(password) <= 128, "Usa da 8 a 128 caratteri.")
                cfg["salt"] = secrets.token_hex(16)
                cfg["hash"] = derive(password, cfg["salt"])
            if body.mode != "off":
                check(cfg.get("hash"), "Imposta prima la password.")
                try:
                    self.start(app)
                except (OSError, subprocess.SubprocessError):
                    raise ValueError(
                        "Non riesco ad avviare HTTPS. Controlla il volume LAN."
                    ) from None
            try:
                put(self.file, cfg)
            except OSError:
                if self.mode == "off":
                    self.stop()
                raise ValueError("Impossibile salvare le impostazioni LAN.") from None
            self.config = cfg
            self.sessions.clear()
            self.attempts.clear()
            self.mode = body.mode
            self.error = ""
            if body.mode == "off":
                self.stop()
            return self.status()

    def qr(self):
        check(self.mode != "off", "Accesso LAN disattivato.")
        data = io.BytesIO()
        qrcode.make(self.url, box_size=8, border=4).save(data, format="PNG")
        return Response(data.getvalue(), media_type="image/png")

    def login(self, password):
        with self.lock:
            now = time.monotonic()
            self.attempts = [at for at in self.attempts if at > now - 60]
            if self.mode == "off":
                raise HTTPException(403)
            if len(self.attempts) >= 6:
                return page("Troppi tentativi. Attendi un minuto.", 429)
            if len(password) > 128 or not hmac.compare_digest(
                derive(password, self.config["salt"]), self.config["hash"]
            ):
                self.attempts.append(now)
                return page("Password non corretta. Riprova.", 401)
            self.attempts.clear()
            self.sessions = {k: v for k, v in self.sessions.items() if v > now}
            if len(self.sessions) >= 32:
                self.sessions.pop(next(iter(self.sessions)))
            token = secrets.token_urlsafe(32)
            self.sessions[token] = now + SESSION_TTL
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(
                COOKIE,
                token,
                max_age=SESSION_TTL,
                secure=True,
                httponly=True,
                samesite="strict",
                path="/",
            )
            return response

    def authorize(self, request):
        path = request.scope["path"]
        writing = request.method not in ("GET", "HEAD")
        if self.mode == "off" or request.headers.get("host") != self.host:
            return Response(status_code=403)
        if (
            request.headers.get("sec-fetch-site") == "cross-site"
            or request.headers.get("origin", "" if writing else self.url) != self.url
        ):
            # A link or QR scanner may start a cross-site navigation. Only
            # return the public login form, even if a session cookie was sent.
            if (
                path == "/"
                and request.method == "GET"
                and request.headers.get("sec-fetch-mode", "navigate") == "navigate"
                and request.headers.get("sec-fetch-dest", "document") == "document"
            ):
                return page()
            return Response(status_code=403)
        if path == "/api/v1/session" and request.method == "POST":
            if (
                not request.headers.get("content-length", "").isdigit()
                or int(request.headers["content-length"]) > 2048
            ):
                return Response(status_code=413)
            request.state.access = "login"
            return None
        with self.lock:
            token = request.cookies.get(COOKIE)
            if self.sessions.get(token, 0) <= time.monotonic():
                if not writing and not path.startswith("/api/"):
                    return page()
                return Response(status_code=401)
            access = self.mode
        request.state.access = access
        if path == "/api/v1/logout" and request.method == "POST":
            with self.lock:
                self.sessions.pop(token, None)
            response = Response(status_code=204)
            response.delete_cookie(
                COOKIE, secure=True, httponly=True, samesite="strict"
            )
            return response
        if access == "off" or (writing and access != "write"):
            return Response(status_code=403)
        if path.startswith(
            (
                "/api/v1/lan",
                "/api/v1/jobs",
                "/api/v1/storage",
                "/api/v1/occupancy",
                "/api/v1/analysis",
                "/api/v1/batches",
            )
        ):
            return Response(status_code=403)
        return None


def page(error="", status=200):
    return HTMLResponse(LOGIN.replace("{{error}}", error), status_code=status)


network = Network(
    os.getenv("TECA_LAN_IP") or "127.0.0.1", os.getenv("TECA_LAN_HOME", "")
)
