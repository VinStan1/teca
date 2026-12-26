from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app import market
from app.db import MODE
from app.main import api


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    assert MODE == "test"
    monkeypatch.setattr(market, "CACHE", {})
    monkeypatch.setattr(market, "NEXT", {})


def product(**changes):
    return {
        "name": "Esempio N° 021 &#8211; Editore",
        "prices": {"currency_code": "EUR", "currency_minor_unit": 2, "price": "1250"},
        "is_in_stock": True,
        "is_purchasable": True,
        "type": "simple",
        "permalink": "https://www.fumetteria.com/shop/esempio-21/",
        **changes,
    }


@pytest.mark.parametrize(
    "title",
    [
        "Esempio 213",
        "Esempio 21bis",
        "Esempio 21 A",
        "Esempio 21B",
        "Esempio 3 del 21 marzo",
        "Altro Esempio 21",
        "Esempio 21 - lotto di fumetti",
        "Esempio 21/22",
        "Esempio 21 – 28",
        "Esempio 21 + 22",
        "Esempio 21 e 22",
        "Esempio 21, 22",
        "Esempio 21 cofanetto",
    ],
)
def test_reject_other_issues_and_lots(title):
    assert not market.matches(title, "Esempio", "21")


def test_matching_and_price_filters():
    assert market.matches("L’esempio n. 12 bis", "L'esempio", "12bis")
    assert market.matches("L'esempio n. 12", "L’esempio", "12")
    assert market.matches("Ésempio n° 000", "Esempio", "0")
    assert market.matches("Esempio 21A", "Esempio", "21a")
    prices = product()["prices"]
    rows = [
        None,
        {},
        product(),
        product(),
        product(permalink="https://www.fumetteria.com.example.org/shop/"),
        product(permalink="https://www.fumetteria.com@evil.example/"),
        product(permalink="javascript:alert(1)"),
        product(is_in_stock=False),
        product(is_purchasable=False),
        product(type="variable"),
        product(prices={**prices, "currency_code": "USD"}),
        product(prices={**prices, "currency_minor_unit": 0}),
        product(prices={**prices, "price_range": {"min_amount": "1250"}}),
        product(prices={**prices, "price": "0"}),
        product(prices={**prices, "price": "0.01"}),
        product(prices=None),
    ]
    root = market.SHOPS["fumetteria"][0]
    for row in rows[4:]:
        assert market.offers([row], root, "Esempio", "21") == []
    assert market.offers(rows, root, "Esempio", "21") == [
        {
            "cents": 1250,
            "title": "Esempio N° 021 – Editore",
            "url": product()["permalink"],
        }
    ]


def test_search_uses_public_fields_and_never_writes(monkeypatch):
    calls = []

    @contextmanager
    def stream(method, url, **kwargs):
        assert method == "GET"
        assert not kwargs["follow_redirects"]
        assert set(kwargs["headers"]) == {"User-Agent", "Accept"}
        calls.append((url, kwargs["params"]))
        yield httpx.Response(200, json=[product()], request=httpx.Request(method, url))

    with TestClient(
        api, base_url="http://127.0.0.1", headers={"X-Teca": "test"}
    ) as client:
        monkeypatch.setattr(market.httpx, "stream", stream)
        data = {
            "kind": "book",
            "series": "Esempio [Serie]",
            "number": "021",
            "privateNotes": "segreto",
            "low": "10",
            "high": "20",
            "paid": "6",
            "gcdSeries": "999",
        }
        created = client.post(
            "/api/v1/action", json={"action": "save", "data": data}
        ).json()
        path = "/api/v1/items/" + str(created["id"])
        before = client.get(path).json()
        body = {"cardRev": before["cardRev"], "series": "Esempio", "shop": "fumetteria"}
        for fail in (
            {"shop": "ebay"},
            {"url": "https://www.ebay.it/"},
            {"cardRev": -1},
        ):
            assert (
                client.post(path + "/prices", json={**body, **fail}).status_code == 422
            )
        assert calls == []
        report = client.post(path + "/prices", json=body).json()
        assert report["checked"] and report["offers"][0]["cents"] == 1250
        assert client.post(path + "/prices", json=body).json() == report
        assert calls == [
            (
                "https://www.fumetteria.com/wp-json/wc/store/v1/products",
                {"search": "Esempio N° 21", "per_page": 40, "_fields": market.FIELDS},
            )
        ]
        assert client.get(path).json() == before


def test_eligibility_and_manual_verification():
    row = {
        "kind": "book",
        "state": "confirmed",
        "owned": 1,
        "cardRev": 1,
        "data": {"series": "A", "number": "012 bis"},
    }
    body = market.Search(series="A", cardRev=1, shop="antro")
    with pytest.raises(ValueError):
        market.validate_item(row, body)
    body.verified = True
    assert market.validate_item(row, body) == "12bis"
    for change in (
        {"kind": "coin"},
        {"state": "pending"},
        {"state": "trash"},
        {"owned": 0},
        {"data": {"series": "A", "number": ""}},
    ):
        with pytest.raises(ValueError):
            market.validate_item({**row, **change}, body)


@pytest.mark.parametrize("status", [302, 429, 500, 200])
def test_errors_are_private_and_not_cached(monkeypatch, status):
    @contextmanager
    def stream(method, url, **kwargs):
        assert kwargs["follow_redirects"] is False
        yield httpx.Response(
            status,
            text="private",
            headers={"Location": "https://example.org"},
            request=httpx.Request(method, url + "?search=private"),
        )

    monkeypatch.setattr(market.httpx, "stream", stream)
    body = market.Search(series="private", cardRev=1, shop="antro")
    with pytest.raises(ValueError) as err:
        market.lookup(body, "7")
    assert "private" not in str(err.value)
    assert not market.CACHE and not market.BUSY
