import json, re
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from .db import js, uid, now, val, one, rows
from .parser import norm, natural, numkey

KINDS = {"book", "art", "coin", "unknown"}
CARD = "kind title series number cycle publisher episode date edition variant format authors language isbn description notes tags subject technique medium page story signed made provenance work referenceText width height thickness diameter weight unit weightUnit".split()
COPY = "label condition defects restoration certificate origin location privateNotes ownership paid acquired favorite owned".split()
EST = "low high currency stamp note".split()
CARD.extend(["genre", "gcdSeries", "wikidataSeries"])
LOCAL_ZONE = ZoneInfo("Europe/Rome")
# A point value is a closed interval with equal endpoints. Derive the type
# from integer cents, including for historic records and restored backups.
ESTIMATE_KIND_SQL = """case
    when e.low is null and e.high is null then 'missing'
    when e.low is null or e.high is null then 'partial'
    when e.low=e.high then 'exact'
    else 'range' end"""


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def date(s):
    if not s:
        return
    try:
        fmt = {4: "%Y", 7: "%Y-%m", 10: "%Y-%m-%d"}[len(s)]
        datetime.strptime(s, fmt)
        check(bool(re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", s)), "Data non valida")
    except (ValueError, TypeError, KeyError):
        raise ValueError("Data non valida. Inserisci AAAA, AAAA-MM oppure AAAA-MM-GG.")


def cents(s):
    if s is None or s == "":
        return None
    try:
        n = Decimal(str(s).replace(",", ".")) * 100
        check(
            n.is_finite() and 0 <= n < 10**15 and n == int(n),
            "Importo non valido. Usa importi positivi o zero e al massimo due decimali.",
        )
        return int(n)
    except InvalidOperation:
        raise ValueError("Importo non valido")


def subset(data, keys):
    obj = {k: data[k] for k in keys if k in data and data[k] is not None}
    check(
        all(
            isinstance(x, (str, bool, int, float)) and len(str(x)) <= 12000
            for x in obj.values()
        ),
        "Valore troppo lungo o non valido",
    )
    return obj


def card(c, data, id=None, ref=False):
    a = subset(data, CARD)
    k = a.get("kind") or "unknown"
    check(k in KINDS, "Tipo sconosciuto")
    for field in ("date", "made"):
        date(a.get(field))
    for f in ("width", "height", "diameter", "weight", "thickness"):
        if a.get(f) not in (None, ""):
            check(
                bool(re.fullmatch(r"\d{1,9}(?:[.,]\d{1,5})?", str(a[f]))),
                "Misura non valida",
            )
            a[f] = float(str(a[f]).replace(",", "."))
    s, n = a.get("series", ""), str(a.get("number", ""))
    t = a.get("title") or " ".join(filter(None, [s, n])) or "Da identificare"
    args = (
        k,
        t,
        s,
        n,
        numkey(n),
        natural(n),
        js(a),
        now(),
        norm(" ".join(map(str, a.values()))),
    )
    if id:
        c.execute(
            "update cards set kind=?,title=?,series=?,number=?,numkey=?,sortkey=?,info=?,updated=?,search=?,rev=rev+1 where id=?",
            (*args, id),
        )
        return id
    return c.execute(
        "insert into cards(kind,title,series,number,numkey,sortkey,info,updated,search,created,reference) values(?,?,?,?,?,?,?,?,?,?,?)",
        (*args, now(), ref),
    ).lastrowid


def estimate(c, id, data):
    lo, hi = cents(data.get("low")), cents(data.get("high"))
    check(lo is None or hi is None or lo <= hi, "La stima minima supera la massima")
    cur = (data.get("currency") or "EUR").upper()
    check(re.fullmatch("[A-Z]{3}", cur), "Valuta non valida")
    date(data.get("stamp"))
    old = c.execute(
        "select low,high,currency,stamp,note,created from estimates where copy=? and current=1",
        (id,),
    ).fetchone()
    changed = not old or tuple(old[:3]) != (lo, hi, cur)
    # The price timestamp belongs to the amount. An edit to the source or
    # reference date alone must not make an old valuation appear recent.
    price_time = now() if changed else old["created"]
    stamp = data.get("stamp", old["stamp"] if old else "") or ""
    if changed and (not stamp or (old and stamp == old["stamp"])):
        stamp = (
            datetime.fromisoformat(price_time).astimezone(LOCAL_ZONE).date().isoformat()
            if lo is not None or hi is not None
            else ""
        )
    v = (lo, hi, cur, stamp, data.get("note") or "")
    if old and tuple(old[:5]) == v:
        return
    c.execute("update estimates set current=0 where copy=? and current=1", (id,))
    if lo is not None or hi is not None or v[3] or v[4]:
        c.execute(
            "insert into estimates(copy,low,high,currency,stamp,note,current,created) values(?,?,?,?,?,?,1,?)",
            (id, *v, price_time),
        )


def copy(c, cid, data, id=None, state="confirmed"):
    a = subset(data, COPY)
    date(a.get("acquired"))
    previous = (
        json.loads(val(c, "select info from copies where id=?", (id,))) if id else {}
    )
    if previous.get("ignored"):
        a["ignored"] = previous["ignored"]
    if "paid" in a:
        price = cents(a.get("paid"))
        a["paid"] = "" if price is None else f"{price / 100:.2f}"
        if price is not None:
            # Keep currency even if this copy has a cost but no estimate.
            previous_currency = (
                previous.get("paidCurrency")
                or val(
                    c,
                    "select (select currency from estimates where copy=? and current=1)",
                    (id,),
                )
                or "EUR"
            )
            currency = (data.get("currency") or previous_currency).upper()
            check(re.fullmatch("[A-Z]{3}", currency), "Valuta non valida")
            a["paidCurrency"] = currency
            if price != cents(previous.get("paid")) or currency != previous_currency:
                a["paidUpdatedAt"] = now()
            elif previous.get("paidUpdatedAt"):
                a["paidUpdatedAt"] = previous["paidUpdatedAt"]
    code = (
        val(c, "select code from copies where id=?", (id,))
        if id
        else "T-" + uid()[:10].upper()
    )
    search = norm(code + " " + " ".join(str(a[k]) for k in COPY if k in a))
    args = (
        cid,
        code,
        bool(a.get("owned", True)),
        bool(a.get("favorite")),
        js(a),
        now(),
        search,
    )
    if id:
        c.execute(
            "update copies set card=?,code=?,owned=?,favorite=?,info=?,updated=?,search=?,rev=rev+1 where id=?",
            (*args, id),
        )
    else:
        id = c.execute(
            "insert into copies(card,code,owned,favorite,info,updated,search,created,state) values(?,?,?,?,?,?,?,?,?)",
            (*args, now(), state),
        ).lastrowid
    if any(k in data for k in EST):
        estimate(c, id, data)
    return id


def touch(c, i):
    c.execute("update copies set rev=rev+1,updated=? where id=?", (now(), i))


def current(c, i):
    r = one(
        c,
        "select p.*,a.kind,a.title,a.rev as cardRev,a.info as shared from copies p join cards a on p.card=a.id where p.id=?",
        (i,),
    )
    check(r, "Elemento non trovato")
    info = json.loads(r["info"])
    r["paid_updated"] = info.get("paidUpdatedAt")
    r["data"] = {
        **json.loads(r["shared"]),
        **subset(info, COPY),
        "owned": bool(r["owned"]),
        "favorite": bool(r["favorite"]),
    }
    r["history"] = rows(
        c,
        f"select e.*, {ESTIMATE_KIND_SQL} as estimate_kind from estimates e where copy=? order by id desc",
        (i,),
    )
    e = next((e for e in r["history"] if e["current"]), {})
    for k in EST:
        x = e.get(k)
        r["data"][k] = (
            f"{x / 100:.2f}"
            if k in ("low", "high") and x is not None
            else x or (info.get("paidCurrency", "EUR") if k == "currency" else "")
        )
    return r


def detail(c, i):
    r = current(c, i)
    r["photos"] = rows(
        c,
        """select f.*,o.path,o.name,o.batch,o.proposal,o.created,b.* from photos f join occurrences o on o.id=f.occurrence join blobs b on b.hash=o.hash where f.copy=? order by f.detached,f.position,f.id""",
        (i,),
    )
    for p in r["photos"]:
        p["proposal"] = json.loads(p["proposal"])
    r["siblings"] = rows(
        c,
        "select id,code,info,state from copies where card=? and state in ('pending','confirmed') order by id",
        (r["card"],),
    )
    r["related"] = rows(
        c,
        """select a.id,a.title,a.kind,l.reason,(select min(id) from copies where card=a.id and state in ('pending','confirmed')) item from relations l join cards a on a.id=case when l.src=? then l.dst else l.src end where l.src=? or l.dst=?""",
        (r["card"],) * 3,
    )
    r["events"] = rows(
        c,
        "select id,action,created,undone from events where leader=? order by id desc",
        (i,),
    )
    return r


def save_item(c, d):
    data = d.get("data", {})
    i = d.get("id")
    if i:
        old = current(c, i)
        check(
            old["rev"] == d.get("rev") and old["cardRev"] == d.get("cardRev"),
            "Scheda già modificata. Riaprila prima di salvare.",
        )
        check(old["state"] in ("pending", "confirmed"), "Elemento non attivo")
        cid = old["card"]
        merged = old["data"] | data
        if subset(merged, CARD) != subset(old["data"], CARD):
            card(c, merged, cid)
        copy(c, cid, merged, i)
    else:
        cid = d.get("card")
        if cid:
            check(
                one(c, "select id from cards where id=?", (cid,)), "Scheda non trovata"
            )
        else:
            cid = card(c, data, ref=d.get("reference", False))
        if d.get("reference"):
            return {"card": cid}
        i = copy(c, cid, data)
        if d.get("editionOf"):
            relate(c, cid, d["editionOf"], "Edizione collegata")
    return {"id": i, "card": cid}


def relate(c, a, b, reason):
    check(a != b, "Seleziona un'altra scheda")
    c.execute("insert or ignore into relations values(?,?,?)", (a, b, reason))


def selected(c, ids):
    check(
        ids and len(set(ids)) == len(ids) and all(type(i) is int for i in ids),
        "Selezione non valida",
    )
    found = {
        r["id"]: r
        for r in rows(
            c,
            "select * from copies where id in (select value from json_each(?))",
            (js(ids),),
        )
    }
    check(len(found) == len(ids), "Selezione non disponibile")
    return [found[i] for i in ids]


def cover(c, i, chosen=None):
    first = one(
        c,
        "select id from photos where copy=? and detached=0 order by (id=?) desc,cover desc,position,id limit 1",
        (i, chosen or -1),
    )
    c.execute(
        "update photos set cover=(id=?) where copy=?", ((first or {}).get("id", -1), i)
    )
    touch(c, i)


def gallery(c, d):
    i = d["id"]
    if "rev" in d:
        check(
            current(c, i)["rev"] == d["rev"],
            "Galleria già modificata. Aggiorna la scheda.",
        )
    check(current(c, i)["state"] in ("pending", "confirmed"), "Oggetto non attivo")
    target = d.get("target")
    source = {r["id"]: r for r in rows(c, "select * from photos where copy=?", (i,))}
    ids = d.get("ids", [])
    check(set(ids) <= source.keys(), "Foto già spostate")
    if d.get("split"):
        a = current(c, i)
        target = copy(c, card(c, a["data"]), {}, state="pending")
    if target:
        check(
            current(c, target)["state"] in ("pending", "confirmed"),
            "Destinazione non attiva",
        )
        c.execute(
            "update photos set copy=?,detached=0,cover=0 where id in (select value from json_each(?))",
            (target, js(ids)),
        )
        cover(c, target)
    for pos, f in enumerate(d.get("photos", [])):
        check(f["id"] in source, "Galleria modificata")
        c.execute(
            "update photos set role=?,position=?,caption=?,detached=? where id=? and copy=?",
            (f["role"], pos, f.get("caption", ""), bool(f.get("detached")), f["id"], i),
        )
    cover(c, i, d.get("cover"))
    return {"id": target or i}


def group(c, d):
    prev = one(c, "select leader from events where token=?", (d.get("token"),))
    if prev:
        return {"id": prev["leader"]}
    ids = d["ids"]
    check(len(ids) >= 2, "Seleziona almeno due elementi")
    selected(c, ids)
    items = [detail(c, i) for i in ids]
    head = items[0]
    same = d["action"] == "copies"
    check(
        len({x["kind"] for x in items}) == 1,
        "Riclassifica i tipi diversi o usa un collegamento bibliografico",
    )
    check(not same or head["kind"] == "book", "Seleziona solo albi")
    for x in items:
        check(x["state"] in ("pending", "confirmed"), "Selezione già elaborata")
        if d.get("versions"):
            check(
                d["versions"].get(str(x["id"])) == [x["rev"], x["cardRev"]],
                "Dati cambiati, ripeti il confronto",
            )
    before = [
        {
            k: x[k]
            for k in (
                "id",
                "card",
                "code",
                "state",
                "data",
                "history",
                "related",
                "photos",
            )
        }
        for x in items
    ]
    data = head["data"].copy()
    for x in items[1:]:
        for k, v in x["data"].items():
            if k not in EST and data.get(k) in ("", None) and v not in ("", None):
                data[k] = v
    if not any(data.get(k) for k in ("low", "high")):
        orig = next((x for x in items if x["data"]["low"] or x["data"]["high"]), head)
        data.update(subset(orig["data"], EST))
    data.update(d.get("values", {}))
    leader = ids[0]
    cid = head["card"]
    if subset(data, CARD) != subset(head["data"], CARD):
        if any(s["id"] not in ids for s in head["siblings"]):
            cid = card(c, data)
        else:
            card(c, data, cid)
    for x in items:
        for link in x["related"]:
            if link["id"] != cid:
                relate(c, cid, link["id"], link["reason"])
    if same:
        c.execute(
            "update copies set card=?,state='confirmed',rev=rev+1,updated=? where id in (select value from json_each(?))",
            (cid, now(), js(ids)),
        )
    else:
        copy(c, cid, data, leader)
        c.execute("update copies set state='confirmed' where id=?", (leader,))
        c.execute(
            "update copies set state='merged',rev=rev+1 where id in (select value from json_each(?))",
            (js(ids[1:]),),
        )
        c.execute(
            "update photos set copy=? where detached=0 and copy in (select value from json_each(?))",
            (leader, js(ids[1:])),
        )
        gallery(
            c, {"id": leader, "photos": d.get("photos", []), "cover": d.get("cover")}
        )
    payload = {"before": before, "after": current(c, leader)["data"], "card": cid}
    c.execute(
        "insert into events(action,leader,payload,created,token) values(?,?,?,?,?)",
        (d["action"], leader, js(payload), now(), d.get("token") or uid()),
    )
    return {"id": leader}


def undo(c, d):
    ev = one(c, "select * from events where id=? and undone=0", (d["event"],))
    check(ev and ev["action"] == "group", "Gruppo non disponibile")
    p = json.loads(ev["payload"])
    i = ev["leader"]
    leader = current(c, i)
    check(
        leader["state"] in ("pending", "confirmed")
        and not one(
            c,
            "select id from events where leader=? and id>? and action='group' and undone=0",
            (i, ev["id"]),
        ),
        "Annulla prima il gruppo più recente e ripristina il principale",
    )
    check(d.get("keep") is not None, "Scegli come riconciliare il principale")
    main = p["before"][0]
    for old in p["before"][1:]:
        check(current(c, old["id"])["state"] == "merged", "Composizione cambiata")
        c.execute(
            "update copies set state=?,rev=rev+1 where id=?", (old["state"], old["id"])
        )
        for f in old["photos"]:
            if f["detached"]:
                continue
            check(
                c.execute(
                    "update photos set copy=?,position=?,role=?,cover=?,caption=?,detached=0 where id=? and copy=?",
                    (
                        old["id"],
                        f["position"],
                        f["role"],
                        f["cover"],
                        f["caption"],
                        f["id"],
                        i,
                    ),
                ).rowcount,
                "Una foto è stata spostata. Riportala al principale prima di annullare.",
            )
    if not d["keep"]:
        cid = main["card"]
        if len(detail(c, i)["siblings"]) > 1:
            cid = card(c, main["data"])
        else:
            card(c, main["data"], cid)
        copy(c, cid, main["data"], i)
        c.execute("update copies set state=? where id=?", (main["state"], i))
        for f in main["photos"]:
            c.execute(
                "update photos set position=?,role=?,cover=?,caption=? where copy=? and id=?",
                (f["position"], f["role"], f["cover"], f["caption"], i, f["id"]),
            )
    else:
        for old in p["before"][1:]:
            if (
                any(old["data"][k] for k in ("low", "high"))
                and all(old["data"][k] == leader["data"][k] for k in EST)
                and all(p["after"][k] == leader["data"][k] for k in EST)
                and any(p["after"][k] != main["data"][k] for k in EST)
            ):
                estimate(c, i, main["data"])
    cover(c, i)
    c.execute("update events set undone=1 where id=?", (ev["id"],))
    return {"id": i}
