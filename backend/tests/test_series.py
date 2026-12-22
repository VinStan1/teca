import pytest
import httpx
from app.db import init, MODE
from app import sources
from app.catalog import copy, card, current
from app.db import db, setting, save
from app.series_edit import Plan, Approval, preview, apply, undo_series, history
from app.review import infer


@pytest.fixture
def env(tmp_path):
    assert MODE == "test"
    root = tmp_path / "test"
    init(root)
    return root, None


def approve(plan, report, join=False):
    return Approval(**plan.model_dump(), token=report["token"], approve=True, join=join)


def test_lookup_uses_only_public_query_and_safe_ids(monkeypatch):
    queries = []
    sources.CACHE.clear()

    def mock(url, params=None):
        queries.append((url, params))
        return {
            "results": [
                {
                    "name": "Book",
                    "api_url": "https://www.comics.org/api/series/2/",
                    "country": "us",
                },
                {
                    "name": "Book",
                    "api_url": "https://www.comics.org/api/series/1/",
                    "country": "it",
                    "publisher": "https://example.com/api/publisher/1/",
                    "language": "it",
                    "year_began": 1988,
                },
            ],
            "count": 2,
            "next": None,
        }

    monkeypatch.setattr(sources, "request", mock)
    body = sources.Lookup(query="Book #7", provider="gcd")
    results = sources.lookup(body)
    assert results["results"][0]["id"] == "1"
    assert results["results"][0]["publisherId"] == ""
    assert sources.lookup(body) == results
    assert queries == [("https://www.comics.org/api/series/name/Book%20%237/", None)]
    for provider in ("entity", "publisher"):
        with pytest.raises(ValueError):
            sources.lookup(sources.Lookup(provider=provider, query="https://invalid"))
    with pytest.raises(ValueError):
        sources.Lookup(provider="gcd", query="Prova", series="Dati locali")


def test_wiki_enrichment_and_failure(monkeypatch):
    def mock(url, params):
        assert url == sources.WD
        if params["action"] == "wbsearchentities":
            return {
                "search": [
                    {"id": "Q2", "label": "A", "description": "personaggio"},
                    {"id": "Q1", "label": "A", "description": "serie a fumetti"},
                ]
            }
        if params["props"] == "claims":
            return {
                "entities": {
                    "Q1": {
                        "claims": {
                            "P136": [
                                {"mainsnak": {"datavalue": {"value": {"id": "Q3"}}}}
                            ]
                        }
                    }
                }
            }
        return {"entities": {"Q3": {"labels": {"it": {"value": "Avventura"}}}}}

    sources.CACHE.clear()
    monkeypatch.setattr(sources, "request", mock)
    assert (
        sources.lookup(sources.Lookup(provider="wikidata", query="Demo"))["results"][0][
            "id"
        ]
        == "Q1"
    )
    assert (
        sources.lookup(sources.Lookup(provider="entity", query="Q1"))["genre"]
        == "Avventura"
    )

    def fail(url, params):
        raise httpx.ReadTimeout("Failure with sensitive request data")

    monkeypatch.setattr(sources, "request", fail)
    with pytest.raises(ValueError, match="non risponde"):
        sources.lookup(sources.Lookup(provider="gcd", query="Demo"))


def test_series_preview_apply_and_undo(env):
    root, _ = env
    with db(root, True) as c:
        data = {
            "kind": "book",
            "series": "Provva",
            "number": "1",
            "publisher": "Mio",
            "title": "Titolo personale",
        }
        a = card(c, data)
        i = copy(c, a, {"paid": "3,50", "low": "10", "high": "15"})
        copy(c, a, {}, state="pending")
        b = card(c, {"kind": "book", "series": "Provva", "number": "2"})
        other = copy(c, b, {})
        art = copy(c, card(c, {"kind": "art", "series": "Provva"}), {})
        save(c, "last", "Provva")
        save(c, "aliases", {"Errore": "Provva"})
        plan = Plan(
            source="Provva",
            destination="Prova",
            alias=True,
            values={
                "publisher": "Editore",
                "genre": "Azione",
                "gcdSeries": "15",
                "wikidataSeries": "Q29",
            },
        )
        before = current(c, i)
        report = preview(c, plan)
        assert current(c, i) == before and history(c) is None
        assert [report[k] for k in ("cards", "copies", "pending", "protected")] == [
            2,
            3,
            1,
            1,
        ]
        result = apply(c, approve(plan, report))
        assert setting(c, "last") == "Prova"
        assert (
            infer("Provva_1_front.jpg", {}, setting(c, "aliases"))["series"] == "Prova"
        )
        x = current(c, i)
        assert x["data"]["genre"] == "Azione" and x["data"]["publisher"] == "Mio"
        assert (
            x["title"] == "Titolo personale"
            and x["history"] == before["history"]
            and x["info"] == before["info"]
        )
        assert (
            current(c, other)["title"] == "Prova 2"
            and current(c, other)["data"]["publisher"] == "Editore"
        )
        assert current(c, art)["data"]["series"] == "Provva"
        undo_series(c, result["key"])
        assert history(c) is None and current(c, i)["data"] == before["data"]
        assert (
            setting(c, "aliases") == {"Errore": "Provva"}
            and setting(c, "last") == "Provva"
        )
        assert current(c, other)["title"] == "Provva 2"


def test_exclude_conflict_and_revisions(env):
    root, _ = env
    with db(root, True) as c:
        data = {"kind": "book", "series": "Bozza", "publisher": "A"}
        a, b = [card(c, data) for _ in range(2)]
        ia, ib = copy(c, a, {}), copy(c, b, {})
        it = copy(c, card(c, dict(data, series="Esistente")), {})
        plan = Plan(
            source="Bozza",
            destination="Esistente",
            values={"publisher": "B"},
            replace=["publisher"],
            exclude=[a],
        )
        r = preview(c, plan)
        assert r["cards"] == 1 and r["overwrites"] == 1 and r["existing"] == 1
        with pytest.raises(ValueError, match="raggruppamento"):
            apply(c, approve(plan, r))
        with pytest.raises(ValueError, match="cambiati"):
            apply(
                c,
                approve(
                    plan.model_copy(update={"destination": "Proposta diversa"}), r, True
                ),
            )
        card(c, dict(data, genre="Autore"), b)
        with pytest.raises(ValueError, match="cambiati"):
            apply(c, approve(plan, r, True))
        result = apply(c, approve(plan, preview(c, plan), True))
        assert (
            current(c, ia)["data"]["series"] == "Bozza"
            and current(c, ib)["data"]["publisher"] == "B"
        )
        assert current(c, it)["data"]["publisher"] == "A"
        assert not setting(c, "aliases")
        card(c, dict(data, series="Esistente", genre="Successivo"), b)
        with pytest.raises(ValueError, match="successive"):
            undo_series(c, result["key"])


def test_reject_unsafe_fields_and_incomplete_selection_alias(env):
    root, _ = env
    with db(root, True) as c:
        a = card(c, dict(kind="book", series="Generica"))
        copy(c, a, {})
        for params in [
            {"values": {"paid": "9"}},
            {"values": {"wikidataSeries": "bad"}},
            {"alias": True, "exclude": [a]},
            {"exclude": [999]},
        ]:
            with pytest.raises(ValueError):
                preview(c, Plan(source="Generica", destination="Test", **params))
