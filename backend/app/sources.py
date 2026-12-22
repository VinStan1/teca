"""Interactive public catalogue lookups. No database or filesystem access."""

import json
import re
import threading
import time
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from .catalog import check
from .parser import norm

GCD = "https://www.comics.org/api/"
WD = "https://www.wikidata.org/w/api.php"
HEADERS = {
    "User-Agent": "Teca/1.0 (desktop comics catalog for personal use; interactive searches) python-httpx/0.28.1",
    "Accept": "application/json",
}
LANGUAGES = {
    "it": "Italiano",
    "fr": "Francese",
    "en": "Inglese",
    "es": "Spagnolo",
    "de": "Tedesco",
    "nl": "Olandese",
    "pt": "Portoghese",
    "ja": "Giapponese",
    "pl": "Polacco",
    "sv": "Svedese",
    "fi": "Finlandese",
    "da": "Danese",
}
CACHE = {}
MUTEX = threading.Lock()
LIMIT = threading.BoundedSemaphore(4)


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["gcd", "wikidata", "publisher", "entity"]
    query: str = Field(min_length=1, max_length=100)
    page: int = Field(default=1, ge=1, le=500)


def text(value, limit=240):
    return " ".join(str(value or "").split())[:limit]


def request(url, params=None):
    with httpx.stream(
        "GET",
        url,
        params=params,
        headers=HEADERS,
        timeout=httpx.Timeout(16.0, connect=6.0),
        follow_redirects=False,
    ) as response:
        if response.status_code == 429:
            raise ValueError(
                "Troppe richieste al catalogo. Attendi qualche minuto prima di riprovare."
            )
        response.raise_for_status()
        check(
            "json" in response.headers.get("content-type", "").lower(),
            "Il catalogo non ha restituito dati leggibili. Riprova più tardi.",
        )
        body = bytearray()
        for block in response.iter_bytes(chunk_size=65536):
            body.extend(block)
            check(
                len(body) <= 16_000_000, "Troppi dati. Prova con parole più specifiche."
            )
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            raise ValueError(
                "Il catalogo ha inviato dati incompleti. Riprova più tardi."
            ) from None
        check(
            isinstance(obj, dict) and "error" not in obj,
            "Catalogo non disponibile. Riprova più tardi.",
        )
        return obj


def gcd_id(url, kind):
    match = re.fullmatch(
        r"https?://(?:www\.)?comics\.org/api/" + kind + r"/([1-9]\d{0,9})/?", str(url)
    )
    return match[1] if match else ""


def gcd(query, page):
    path = quote(query, safe="")
    obj = request(
        GCD + "series/name/" + path + "/", {"page": page} if page > 1 else None
    )
    matches = []
    for row in obj["results"]:
        rid = gcd_id(row.get("api_url"), "series")
        title = text(row.get("name"))
        if not rid or not title:
            continue
        lang = text(row.get("language"))
        matches.append(
            {
                "id": rid,
                "name": title,
                "country": text(row.get("country")).upper(),
                "language": LANGUAGES.get(lang, lang),
                "year": text(row.get("year_began")),
                "end": text(row.get("year_ended")),
                "format": text(row.get("publishing_format")),
                "publisherId": gcd_id(row.get("publisher"), "publisher"),
                "issues": len(row.get("active_issues") or []),
                "rank": (0 if row.get("country") == "it" else 3 if lang == "it" else 6)
                + (
                    0
                    if norm(title) == norm(query)
                    else 1
                    if norm(title).startswith(norm(query))
                    else 2
                ),
            }
        )
    return {
        "results": sorted(matches, key=lambda a: a["rank"]),
        "more": bool(obj.get("next")) and page < 500,
        "count": obj.get("count"),
    }


def wiki(query, page):
    params = {
        "action": "wbsearchentities",
        "search": query,
        "language": "it",
        "uselang": "it",
        "type": "item",
        "format": "json",
        "limit": 12,
        "continue": (page - 1) * 12,
    }
    obj = request(WD, params)
    matches = []
    for item in obj["search"]:
        desc = text(item.get("description"))
        if not re.fullmatch(r"Q[1-9]\d{0,11}", item["id"]):
            continue
        rank = (
            0
            if re.search(
                r"collana|serie a fumetti|comic (book )?series|rivista|testata|manga",
                desc,
                re.I,
            )
            else 1
        )
        if re.search(r"personaggio|videogioco|film |character|televisiv", desc, re.I):
            rank = 2
        matches.append(
            {
                "id": item["id"],
                "name": text(item.get("label") or item["id"]),
                "description": desc,
                "rank": rank,
            }
        )
    return {
        "results": sorted(matches, key=lambda a: a["rank"]),
        "more": "search-continue" in obj and page < 40,
    }


def entity(qid):
    params = {"action": "wbgetentities", "format": "json", "languages": "it|en"}
    data = request(WD, {**params, "ids": qid, "props": "claims"})["entities"][qid]
    claims = data.get("claims", {})
    fields = {
        "genre": "P136",
        "publisher": "P123",
        "language": "P407",
        "type": "P31",
        "country": "P495",
    }
    groups = {}
    for key, prop in fields.items():
        ids = []
        for record in claims.get(prop, []):
            value = record.get("mainsnak", {}).get("datavalue", {}).get("value", {})
            rid = value.get("id", "") if isinstance(value, dict) else ""
            if (
                record.get("rank") != "deprecated"
                and re.fullmatch(r"Q[1-9]\d{0,11}", rid)
                and rid not in ids
            ):
                ids.append(rid)
        groups[key] = ids[:7]
    keys = sorted({rid for ids in groups.values() for rid in ids})
    if not keys:
        return {}
    labels = request(WD, {**params, "ids": "|".join(keys), "props": "labels"})[
        "entities"
    ]

    def name(rid):
        obj = labels.get(rid, {}).get("labels", {})
        return text((obj.get("it") or obj.get("en") or {}).get("value"))

    return {
        key: text(", ".join(filter(None, map(name, ids))), 400)
        for key, ids in groups.items()
    }


def lookup(body: Lookup):
    provider = body.provider
    q = " ".join(body.query.split())
    if provider == "publisher":
        check(re.fullmatch(r"[1-9]\d{0,9}", q), "Editore non valido")
    elif provider == "entity":
        check(re.fullmatch(r"Q[1-9]\d{0,11}", q), "Identificativo Wikidata non valido")
    else:
        check(
            len(q) >= 2
            and any(c.isalnum() for c in q)
            and not re.search(r"\\|(?:^|/)\.{1,2}(?:/|$)", q),
            "Inserisci almeno due caratteri del titolo.",
        )
    key = (provider, q, body.page)
    with MUTEX:
        hit = CACHE.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
    check(
        LIMIT.acquire(blocking=False), "Attendi la conclusione delle ricerche in corso."
    )
    try:
        if provider == "gcd":
            out = gcd(q, body.page)
        elif provider == "wikidata":
            out = wiki(q, body.page)
        elif provider == "publisher":
            out = {"publisher": text(request(GCD + "publisher/" + q + "/")["name"])}
        else:
            out = entity(q)
    except httpx.TimeoutException:
        raise ValueError(
            "Il catalogo non risponde in tempo. Riprova tra poco."
        ) from None
    except (
        httpx.HTTPError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        UnicodeError,
    ):
        raise ValueError(
            "Non riesco a consultare il catalogo. Verifica la connessione o riprova più tardi."
        ) from None
    finally:
        LIMIT.release()
    with MUTEX:
        if len(CACHE) >= 96:
            CACHE.pop(next(iter(CACHE)))
        CACHE[key] = (time.monotonic() + 900, out)
    return out
