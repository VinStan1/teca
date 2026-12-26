"""Interactive, read-only offer searches via the public WooCommerce Store API."""

import html
import json
import re
import threading
import time

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .catalog import check
from .db import now
from .parser import norm
from .sources import HEADERS

# Fixed origins and each shop's usual spelling of the issue number.
SHOPS = {
    "antro": ("https://lantrodeifumetti.it", ""),
    "collezionisti": ("https://www.icollezionisti.com/blog", ""),
    "fumetteria": ("https://www.fumetteria.com", "N° "),
}
FIELDS = "id,name,prices,permalink,is_in_stock,type,is_purchasable"
BUNDLES = re.compile(
    r"\b(lott[oi]|blocco|blocchi|collezione completa|serie completa|sequenza|"
    r"cofanett[oi]|raccolt[ae]|bundle|stock|numeri|nn|volumi|pack|set)\b"
)
CACHE = {}
NEXT = {}
MUTEX = threading.Lock()
BUSY = set()
PUNCTUATION = str.maketrans({"’": "'", "‘": "'", "–": "-", "—": "-", "‑": "-"})


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    shop: str = Field(max_length=32)
    series: str = Field(min_length=1, max_length=120)
    cardRev: int
    verified: bool = False


def validate_item(item, body):
    data = item["data"]
    check(
        item["kind"] == "book" and item["owned"] and item["state"] == "confirmed",
        "Scegli un albo confermato e in collezione.",
    )
    check(
        item["cardRev"] == body.cardRev, "Scheda modificata. Riaprila prima di cercare."
    )
    check(
        str(data.get("series") or "").strip()
        and (data.get("gcdSeries") or data.get("wikidataSeries") or body.verified),
        "Verifica prima il nome della collana.",
    )
    check(body.shop in SHOPS and norm(body.series), "Controlla la fonte e la collana.")
    raw = str(data.get("number", "")).strip()
    match = re.fullmatch(r"([0-9]{1,8})\s*(bis|ter|[a-z])?", raw, re.I)
    check(match, "Questo formato di numero richiede una ricerca manuale.")
    return str(int(match[1])) + (match[2] or "").lower()


def matches(title, series, number):
    # Anchor the series and the first issue token. A year, price or later
    # issue in a lot must never qualify a different issue as a match.
    name = norm(title.translate(PUNCTUATION))
    if BUNDLES.search(name) or re.search(r"\d\s*(?:[+/&,–—-]|\be\b)\s*\d", title, re.I):
        return False
    m = re.match(
        re.escape(norm(series.translate(PUNCTUATION)))
        + r" (?:(?:numero|n|vol|volume) )?([0-9]+)(?:\s*(bis|ter|[a-z]))?\b",
        name,
    )
    return bool(m and (m[1].lstrip("0") or "0") + (m[2] or "") == number)


def offers(rows, root, series, number):
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("prices"), dict):
            continue
        prices = row["prices"]
        amount = prices.get("price")
        url = row.get("permalink")
        title = row.get("name")
        if not (
            row.get("type") == "simple"
            and row.get("is_in_stock") is True
            and row.get("is_purchasable") is True
            and prices.get("currency_code") == "EUR"
            and prices.get("currency_minor_unit") == 2
            and not prices.get("price_range")
            and isinstance(amount, str)
            and re.fullmatch(r"[0-9]{1,12}", amount)
            and int(amount) > 0
            and isinstance(url, str)
            and url.startswith(root + "/")
            and not re.search(r"[\s\\?#]", url)
            and len(url) <= 1024
            and isinstance(title, str)
            and len(title) <= 500
        ):
            continue
        title = " ".join(html.unescape(title).split())
        if matches(title, series, number):
            result[url] = {"title": title, "cents": int(amount), "url": url}
    return sorted(result.values(), key=lambda row: row["cents"])


def fetch(root, query):
    with httpx.stream(
        "GET",
        root + "/wp-json/wc/store/v1/products",
        params={"search": query, "per_page": 40, "_fields": FIELDS},
        headers=HEADERS,
        follow_redirects=False,
        timeout=httpx.Timeout(10, connect=5),
    ) as response:
        response.raise_for_status()
        check(
            "application/json" in response.headers.get("content-type", "").lower(),
            "Risposta del negozio non leggibile.",
        )
        buf = bytearray()
        for block in response.iter_bytes(chunk_size=65536):
            buf.extend(block)
            check(len(buf) <= 1_000_000, "Risposta troppo grande. Affina la ricerca.")
        rows = json.loads(buf)
        check(isinstance(rows, list), "Catalogo non disponibile.")
        return rows


def lookup(body, number):
    root, marker = SHOPS[body.shop]
    series = " ".join(body.series.translate(PUNCTUATION).split())
    query = f"{series} {marker}{number}"
    key = (body.shop, query)
    with MUTEX:
        hit = CACHE.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        check(
            body.shop not in BUSY and NEXT.get(body.shop, 0) <= time.monotonic(),
            "Attendi prima di riprovare con questo negozio.",
        )
        BUSY.add(body.shop)
        NEXT[body.shop] = time.monotonic() + 2
    try:
        rows = fetch(root, query)
        report = {"checked": now(), "offers": offers(rows, root, series, number)}
        with MUTEX:
            if len(CACHE) >= 96:
                CACHE.pop(next(iter(CACHE)))
            CACHE[key] = (time.monotonic() + 600, report)
        return report
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            with MUTEX:
                NEXT[body.shop] = time.monotonic() + 60
            raise ValueError("Troppe richieste. Riprova tra qualche minuto.") from None
        raise ValueError("Catalogo non disponibile. Riprova più tardi.") from None
    except (httpx.HTTPError, json.JSONDecodeError, UnicodeError, RecursionError):
        raise ValueError("Negozio non raggiungibile o risposta non valida.") from None
    finally:
        with MUTEX:
            BUSY.discard(body.shop)
