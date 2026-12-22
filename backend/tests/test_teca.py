import zipfile, shutil, json
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app import db as store
from app.db import db, init, uid, MODE, put
from app.catalog import (
    copy,
    save_item,
    card,
    detail,
    group,
    undo,
    gallery,
    estimate,
    date,
    cents,
    relate,
)
from app.query import find, stats, bulk, collections, analytics
from app.parser import parse, natural, numkey
from app.media import digest, enough
from app.imports import analyze, import_all, undo_batch
from app.backups import backup, validate, export, safe_cell, audit
from app.main import api
from .fixtures_source import create

assert MODE == "test"
store.HOME.mkdir(exist_ok=True, parents=True)


def step(*a):
    pass


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "test"
    source = tmp_path / "images"
    init(root)
    create(source)
    put(root / "analysis.json", analyze(source=source))
    return root, source


@pytest.mark.parametrize(
    "name,number,role",
    [
        ("Zagor_1_front.jpg", "1", "fronte"),
        ("Zagor_1_back.JPG", "1", "retro"),
        ("Zagor_1_front (1).jpg", "1", "fronte"),
        ("Zagor_001_front.jpg", "001", "fronte"),
        ("Zagor_n. 12 bis_retro.tif", "12 bis", "retro"),
        ("Zagor_12A_front.png", "12A", "fronte"),
        ("Zagor_1985_n_27_front.jpg", "27", "fronte"),
        ("Zagor_0_front.jpg", "0", "fronte"),
        ("Zagor_7_ristampa_front.jpg", "7", "fronte"),
        ("Zagor_7_variant_A.png", "7", "altro"),
    ],
)
def test_parser(name, number, role):
    x = parse("ZAGOR/" + name)
    assert (x["kind"], x["series"], x["number"], x["role"]) == (
        "book",
        "Zagor",
        number,
        role,
    )


def test_copy_condition_updates_and_ungraded_filter(env):
    root, _ = env
    with db(root, True) as c:
        cid = card(c, {"kind": "book", "series": "Prova", "number": "5"})
        first = copy(c, cid, {"low": 10, "high": 12, "paid": 4}, state="pending")
        second = copy(c, cid, {"condition": "Ottimo"})
        third = copy(c, card(c, {"kind": "unknown"}), {"condition": "Da valutare"})
        before = detail(c, first)
        q = {"condition": "Da valutare"}
        assert set(find(c, q, True)) == {first, third}
        row = next(r for r in find(c, q)["items"] if r["id"] == first)
        change = {k: row[k] for k in ("id", "rev", "cardRev")}
        save_item(c, {**change, "data": {"condition": "Buono"}})
        after = detail(c, first)
        assert after["state"] == "pending" and after["data"]["condition"] == "Buono"
        assert after["history"] == before["history"]
        assert after["paid_updated"] == before["paid_updated"]
        assert detail(c, second)["data"]["condition"] == "Ottimo"
        with pytest.raises(ValueError, match="già modificata"):
            save_item(c, {**change, "data": {"condition": "Scarso"}})
        bulk(c, {"action": "edit", "ids": [first, third], "values": {"condition": ""}})
        assert set(find(c, q, True)) == {first, third}
        assert [x["condition"] for x in analytics(c)] == [
            "Da valutare",
            "Ottimo",
            "Da valutare",
        ]


def test_analytics_owned_copies_and_current_prices(env):
    root, _ = env
    with db(root) as c:
        cid = card(c, {"kind": "book", "series": "Prova", "publisher": "Stampa"})
        first = copy(c, cid, {"low": 1, "high": 8, "paid": "0,00"})
        second = copy(c, cid, {"low": "1,23", "high": "7,50"}, state="pending")
        copy(c, cid, {"owned": False, "low": 99, "high": 99})
        copy(c, cid, {"low": 77, "high": 77}, state="trash")
        estimate(c, first, {"low": 5, "high": 5})
        a, b = analytics(c)
        assert (a["id"], a["paid"], a["low"], a["high"]) == (first, 0, 500, 500)
        assert a["estimated"] and a["paid_updated"] and a["publisher"] == "Stampa"
        assert (b["id"], b["state"], b["paid"]) == (second, "pending", None)
        assert (b["low"], b["high"]) == (123, 750)


def test_analytics_foreign_cost_without_estimate(env):
    root, _ = env
    with db(root) as c:
        cid = card(c, {"kind": "art"})
        i = copy(c, cid, {"currency": "USD", "paid": "4.50"})
        assert detail(c, i)["data"]["currency"] == "USD"
        (item,) = analytics(c)
        assert item["currency"] == "USD" and item["paid"] == 450
        assert item["estimate_kind"] == "missing" and item["estimated"] is None


def test_special():
    x = parse("Fototavoleoriginali/DSCN2148.JPG")
    assert x["kind"] == "art" and not x["number"] and not x["page"]
    x = parse("Fototavoleoriginali/Zagor_n_15_tav_07.jpg")
    assert x["page"] == "07" and x["reference"] == "Zagor 15" and not x["number"]
    assert parse("Varie/IMG_20240102_123456.jpg")["kind"] == "unknown"
    assert parse("Raccolta/Città/Città_12_front.jpg")["series"] == "Città"
    assert numkey("001") == numkey("1")
    assert sorted(["10", "2", "12 bis", "12A", "1"], key=natural) == [
        "1",
        "2",
        "10",
        "12A",
        "12 bis",
    ]
    for s in ("1982", "1982-05", "2024-02-29"):
        date(s)
    for s in ("1982-13", "2023-02-29", "123"):
        with pytest.raises(ValueError):
            date(s)
    assert cents("0") == 0 and cents("") is None and cents("12,71") == 1271
    assert safe_cell(" =sum(A1)").startswith("'")
    with pytest.raises(ValueError):
        enough(store.HOME, 2**60)


def test_flow(env):
    root, source = env
    before = {p: digest(p) for p in source.rglob("*") if p.is_file()}
    r = import_all(root, step, source=source)
    assert r["new"] == 5 and r["repeated"] == 1
    with db(root, True) as c:
        data = find(c, {})["items"]
        assert len(data) == 5 and stats(c)["blobs"] == 4
        a, b, d, e, f = [
            next(x["id"] for x in data if x["name"] == name)
            for name in (
                "Zagor_1_front.jpg",
                "Zagor_1_front (1).jpg",
                "Zagor_1_back.jpg",
                "Zagor_1_front_copia.jpg",
                "DSCN2148.JPG",
            )
        ]
        assert detail(c, f)["kind"] == "art" and not detail(c, f)["data"]["number"]
        args = {"action": "group", "ids": [a, b, d], "token": uid()}
        group(c, args)
        group(c, args)
        assert stats(c)["total"] == 3 and len(detail(c, a)["photos"]) == 3
        group(c, {"action": "copies", "ids": [a, e]})
        bulk(c, {"action": "confirm", "ids": [f]})
        estimate(c, a, {"low": "15", "high": "25"})
        estimate(c, e, {"low": "35", "high": "45"})
        with pytest.raises(ValueError):
            estimate(c, a, {"low": "25", "high": "15"})
        photos = detail(c, a)["photos"][::-1]
        gallery(c, {"id": a, "photos": photos, "cover": photos[0]["id"]})
        total = stats(c)
        assert total["cards"] == 2 and total["confirmed"] == 3 and total["images"] == 5
        assert total["values"] == [
            dict(
                currency="EUR",
                valued=2,
                low=5000,
                high=7000,
                exact_count=0,
                range_count=2,
            )
        ]
        snap = detail(c, a)
    assert before == {p: digest(p) for p in before}
    assert import_all(root, step, source=source)["unchanged"] == 5
    with db(root) as c:
        assert detail(c, a) == snap and stats(c) == total
    z = store.BACK / backup(root, step)["file"]
    shutil.rmtree(source)
    res = validate(root, z, step, True)
    rest = store.HOME / res["profile"]
    with db(rest, True) as c:
        assert stats(c) == total and detail(c, a) == snap
        undo(c, {"event": 1, "keep": True})
        assert stats(c)["total"] == 5 and stats(c)["values"] == total["values"]
        assert all(len(detail(c, i)["photos"]) == 1 for i in [a, b, d, e, f])
    assert not audit(rest, step)["damaged"]
    with db(root) as c:
        assert detail(c, a) == snap
    for case in ("../abc", "C:/evil", "missing", "corrupt", "double"):
        broken = root / (case.split("/")[-1] + ".zip")
        with zipfile.ZipFile(broken, "w") as out, zipfile.ZipFile(z) as zin:
            for name in zin.namelist():
                if case == "missing" and name.startswith("originals/"):
                    continue
                out.writestr(
                    name,
                    b"bad"
                    if case == "corrupt" and name == "catalog.sqlite"
                    else zin.read(name),
                )
            if "/" in case:
                out.writestr(case, "bad")
            if case == "double":
                with pytest.warns(UserWarning):
                    out.writestr("catalog.sqlite", "bad")
        with pytest.raises(ValueError):
            validate(root, broken, step, True)
        with db(root) as c:
            assert stats(c) == total


def test_versions(env):
    root, s = env
    file = s / "ZAGOR/Zagor_1_front.jpg"
    for i in range(12):
        shutil.copyfile(file, s / f"test_{i}.jpg")
    shutil.copyfile(file, s / file.name)
    (s / "x.tiff").write_bytes(b"bad")
    im = Image.new("CMYK", (3000, 3500))
    ex = Image.Exif()
    ex[274] = 6
    im.save(s / "rotated.jpg", exif=ex)
    put(root / "analysis.json", analyze(source=s))

    def pause(done, *a):
        if done >= 10:
            raise InterruptedError

    batch = uid()
    with pytest.raises(InterruptedError):
        import_all(root, pause, batch, source=s)
    r = import_all(root, step, batch, source=s)
    assert r["new"] == 20 and r["placeholders"] == 1
    file.write_bytes(b"changed")
    (s / file.name).rename(s / "new.jpg")
    put(root / "analysis.json", analyze(source=s))
    r = import_all(root, step, source=s)
    assert r["new"] == 1 and r["version"] == 1 and r["unchanged"] == 18
    with db(root, True) as c:
        assert stats(c)["total"] == 22
        bulk(c, {"action": "edit", "ids": [1, 2], "values": {"location": "A"}})
        assert undo_batch(c, batch)["count"] == 18
        bulk(c, {"action": "restore", "ids": [3]})
    with zipfile.ZipFile(store.BACK / export(root, step, images=True)["file"]) as z:
        assert len([n for n in z.namelist() if n.startswith("immagini/")]) == 22


def test_nested(env):
    root, s = env
    import_all(root, step, source=s)
    with pytest.raises(ValueError), db(root, True) as c:
        group(
            c,
            {
                "action": "group",
                "ids": [2, 3],
                "photos": [{"id": 999, "role": "altro"}],
            },
        )
    with db(root, True) as c:
        assert stats(c)["total"] == 5
        for pair in [[2, 3], [2, 4]]:
            group(c, {"ids": pair, "action": "group"})
        for event in (2, 1):
            undo(c, {"event": event, "keep": False})
        assert stats(c)["total"] == 5
        group(c, {"action": "group", "ids": [2, 3]})
        gallery(c, {"id": 2, "ids": [3], "split": True})
        assert stats(c)["total"] == 5


def test_model(env):
    root, _ = env
    with db(root, True) as c:
        a = card(c, {"kind": "book", "number": "12", "series": "Storie"})
        b = card(c, {"kind": "art", "page": "7"})
        relate(c, b, a, "Pubblicazione")
        x = copy(c, a, {"low": 15, "high": 25})
        copy(c, a, {"low": 35, "high": 45})
        y = copy(c, b, {"low": 0})
        ref = card(c, {"kind": "book", "number": "22"}, ref=True)
        relate(c, b, ref, "Pubblicazione")
        assert (
            stats(c)["books"] == 1
            and stats(c)["confirmed"] == 3
            and stats(c)["values"][0]["high"] == 7000
        )
        assert len(detail(c, y)["related"]) == 2 and len(detail(c, x)["siblings"]) == 2
        for n in ("10", "100", "001", "1", "2"):
            copy(c, card(c, {"kind": "book", "number": n, "series": "Zágor"}), {})
        assert find(c, {"q": "zagor 1", "kind": "book"})["items"][0]["number"] in (
            "1",
            "001",
        )


def test_review(env):
    from app.review import propose, suggestions, infer

    root, source = env
    import_all(root, step, source=source)
    with db(root, True) as c:
        rows = find(c, {"kind": "book"})["items"]
        i = next(x["id"] for x in rows if x["twins"] == 2)
        assert suggestions(c, detail(c, i))[0]["score"] == 0
        args = dict(source="Zagor", destination="Zagor Serie")
        prev = propose(c, dict(args, action="aliasPreview"))
        assert prev["count"] == 4 and detail(c, i)["data"]["series"] == "Zagor"
        propose(c, dict(args, action="aliasApply", count=4))
        assert detail(c, i)["data"]["series"] == "Zagor Serie"
        store.save(c, "rules", {"ZAGOR": {"series": "Nuovo"}})
        assert propose(c, dict(action="rulesPreview"))["count"] == 0
        assert (
            infer("ZAGOR/Zagor_1_front.jpg", {}, store.setting(c, "aliases"))["series"]
            == "Zagor Serie"
        )


def test_mixed_valuations(env):
    root, _ = env
    with db(root, True) as c:
        cid = card(c, {"kind": "book", "title": "Prova stime"})
        a = copy(c, cid, {"low": "30,50", "high": "30.50", "paid": "12,40"})
        b = copy(c, cid, {"low": "15", "high": "25"})
        copy(c, cid, {"low": 0, "high": 0})
        copy(c, cid, {"high": 10})
        copy(c, cid, {"paid": 50})
        copy(c, cid, {"low": 100, "high": 100}, state="pending")
        copy(c, cid, {"low": 100, "high": 200, "owned": False})
        copy(c, cid, {"low": 10, "high": 11, "currency": "USD"})
        assert stats(c)["values"] == [
            dict(
                currency="EUR",
                valued=3,
                low=4550,
                high=5550,
                exact_count=2,
                range_count=1,
            ),
            dict(
                currency="USD",
                valued=1,
                low=1000,
                high=1100,
                exact_count=0,
                range_count=1,
            ),
        ]
        for kind, n in [("exact", 2), ("range", 2), ("partial", 1), ("missing", 1)]:
            page = find(c, {"estimate_kind": kind, "state": "confirmed", "owned": 1})
            assert page["total"] == n
            assert all(i["estimate_kind"] == kind for i in page["items"])
        estimate(c, a, {"low": 28, "high": 32})
        assert detail(c, a)["data"]["paid"] == "12.40"
        assert [x["estimate_kind"] for x in detail(c, a)["history"]] == [
            "range",
            "exact",
        ]
        assert stats(c)["values"][0]["low"] == 4300
        estimate(c, b, {"low": "0", "high": "0"})
        assert stats(c)["values"][0]["high"] == 3200
        with pytest.raises(ValueError):
            estimate(c, a, {"low": -1, "high": -1})
    with zipfile.ZipFile(store.BACK / export(root, step)["file"]) as z:
        records = json.loads(z.read("catalogo.json"))["stime"]
        assert {r["estimate_kind"] for r in records} == {"exact", "range", "partial"}
        assert (
            "estimate_kind" in z.read("stime.csv").decode("utf-8-sig").splitlines()[0]
        )


def test_price_update_dates(env, monkeypatch):
    from app.catalog import save_item

    root, _ = env
    with db(root, True) as c:

        def update(**values):
            old = detail(c, i)
            save_item(
                c, dict(id=i, rev=old["rev"], cardRev=old["cardRev"], data=values)
            )
            return detail(c, i)

        # A UTC evening can already be the following day in Italy.
        first = "2026-01-02T23:30:00+00:00"
        second = "2026-07-12T22:30:00+00:00"
        monkeypatch.setattr("app.catalog.now", lambda: first)
        i = copy(
            c,
            card(c, {"kind": "book"}),
            {"low": 0, "high": 0, "paid": 0, "acquired": "1990-05"},
        )
        r = detail(c, i)
        assert r["data"]["stamp"] == "2026-01-03"
        assert r["paid_updated"] == first == r["history"][0]["created"]
        monkeypatch.setattr("app.catalog.now", lambda: second)
        r = update(location="Ripiano", note="Annotazione")
        assert r["paid_updated"] == first == r["history"][0]["created"]
        assert r["data"]["stamp"] == "2026-01-03"
        r = update(low="15,00", high="25")
        assert r["paid_updated"] == first
        assert (
            r["data"]["stamp"] == "2026-07-13" and r["history"][0]["created"] == second
        )
        count = len(r["history"])
        r = update(paid="9,95")
        assert r["paid_updated"] == second and r["data"]["acquired"] == "1990-05"
        monkeypatch.setattr("app.catalog.now", lambda: "2026-12-01T04:05:06+00:00")
        r = update(paid="9.95", condition="Ottimo")
        assert r["paid_updated"] == second and len(r["history"]) == count
        assert find(c, {})["items"][0]["estimate_updated"] == second
        assert "paidUpdatedAt" not in r["data"]


def test_first_available_front_by_number(env):
    from app.media import register

    root, _ = env
    with db(root, True) as c:

        def issue(number, series="Archi"):
            return copy(c, card(c, dict(kind="book", series=series, number=number)), {})

        def attach(i, role, valid=True):
            meta = dict(
                format="JPEG",
                width=100,
                height=100,
                pages=1,
                status="ok" if valid else "Illeggibile",
            )
            register(
                c, uid(), "foto.jpg", uid(), {"role": role}, (uid() * 2, 20, meta), i
            )
            return c.execute("select max(id) from photos").fetchone()[0]

        late = attach(issue("10"), "fronte")
        i = issue("002")
        attach(i, "retro")
        first = attach(i, "front")
        early = issue("1")
        fallback = attach(early, "retro")
        attach(early, "fronte", False)
        attach(issue("0"), "fronte")
        bulk(c, {"action": "trash", "ids": [4]})
        attach(issue("", "Altra"), "fronte")
        issue("3", "")
        series = collections(c)
        assert [x["series"] for x in series] == ["Altra", "Archi", ""]
        assert series[1]["photo"] == first and series[1]["cover_number"] == "002"
        assert series[1]["total"] == series[1]["cards"] == series[1]["numbers"] == 3
        assert series[2]["photo"] is None and find(c, {"no_series": 1})["total"] == 1
        c.execute("update photos set detached=1 where id=?", (first,))
        assert collections(c)[1]["photo"] == late
        c.execute("update photos set detached=1 where id=?", (late,))
        assert collections(c)[1]["photo"] == fallback


def test_api():
    with TestClient(api, base_url="http://127.0.0.1") as t:
        p = "/api/v1/"
        assert t.post(p + "action", json={"action": "save"}).status_code == 409
        assert (
            t.get(p + "items", headers={"Origin": "http://example.org"}).status_code
            == 403
        )
        assert t.get(p + "missing").status_code == 404
        t.headers.update({"X-Teca": "test"})
        r = t.post(
            p + "action", json={"action": "save", "data": {"kind": "coin"}}
        ).json()
        row = t.get(p + "items/" + str(r["id"])).json()
        change = {
            "action": "save",
            "id": r["id"],
            "rev": row["rev"],
            "cardRev": row["cardRev"],
            "data": {"title": "Moneta"},
        }
        assert t.post(p + "action", json=change).status_code == 200
        assert t.post(p + "action", json=change).status_code == 422
