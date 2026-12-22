from .db import rows, one, val, js, now
from .catalog import (
    check,
    selected,
    current,
    card,
    copy,
    CARD,
    cents,
    ESTIMATE_KIND_SQL,
)
from .parser import norm, numkey
import re

JOIN = """ from copies p join cards a on a.id=p.card
 left join estimates e on e.copy=p.id and e.current=1
 left join photos f on f.copy=p.id and f.cover=1 and f.detached=0
 left join occurrences o on o.id=f.occurrence left join blobs b on b.hash=o.hash """
ACTIVE = "p.state in ('pending','confirmed')"
CONDITION = "coalesce(nullif(p.info->>'condition',''),'Da valutare')"
GALLERY = " from photos x join occurrences y on y.id=x.occurrence where x.copy=p.id and x.detached=0 "


def find(c, q, ids=False):
    w = [ACTIVE]
    args = {}
    if q.get("state") in ("trash", "confirmed", "pending"):
        w = ["p.state=:state"]
        args["state"] = q["state"]
    if q.get("kind") == "comics":
        w.append("a.kind!='coin'")
    elif q.get("kind"):
        w.append("a.kind=:kind")
        args["kind"] = q["kind"]
    if q.get("estimate_kind"):
        w.append(f"({ESTIMATE_KIND_SQL})=:estimate_kind")
        args["estimate_kind"] = q["estimate_kind"]
    if q.get("no_series"):
        w.append("a.series=''")
    for k, field in {
        "series": "a.series",
        "cycle": "a.info->>'cycle'",
        "publisher": "a.info->>'publisher'",
        "genre": "a.info->>'genre'",
        "condition": CONDITION,
        "year": "substr(a.info->>'date',1,4)",
        "number": "a.numkey",
    }.items():
        if q.get(k):
            args[k] = numkey(q[k]) if k == "number" else q[k]
            w.append(field + "=:" + k)
    for k, part in {
        "batch": "y.batch=:batch",
        "folder": "substr(y.path,1,length(y.path)-length(y.name))=:folder",
    }.items():
        if q.get(k):
            w.append("exists(select 1" + GALLERY + " and " + part + ")")
            args[k] = q[k]
    flags = {
        "favorite": "p.favorite=1",
        "empty": "f.id is null",
        "multiple": "(select count(*) from copies s where s.card=p.card and s.state in ('pending','confirmed'))>1",
        "uncertain": "json_array_length(o.proposal,'$.warnings')>0",
        "missing": "(a.number='' or a.series='')",
        "identical": "exists(select 1 from occurrences z where z.hash=o.hash and z.id!=o.id)",
        "matches": "a.series!='' and a.numkey!='' and exists(select 1 from cards h join copies s on s.card=h.id where h.numkey=a.numkey and h.series=a.series and s.id!=p.id and s.state in ('pending','confirmed'))",
        "owned": "p.owned=1",
    }
    for k, part in flags.items():
        if q.get(k):
            w.append(part)
    for k, part in {"min": "e.high>=:min", "max": "e.low<=:max"}.items():
        if q.get(k):
            w.append(part + " and e.currency='EUR'")
            args[k] = cents(q[k])
    order = {
        "recent": "p.id desc",
        "old": "p.id",
        "title": "a.title collate nocase",
        "value": "e.high desc",
        "number": "a.series collate nocase,a.sortkey",
        "code": "p.code",
        "file": "o.path",
    }.get(q.get("sort"), "a.series collate nocase,a.sortkey")
    if q.get("q"):
        query = norm(q["q"])[:150]
        if re.fullmatch(r"[a-z0-9]+", q["q"]):
            query = q["q"].lower()
        for ix, t in enumerate(query.split()[:12]):
            key = "term" + str(ix)
            part = f"instr(a.search,:{key}) or instr(p.search,:{key}) or exists(select 1 {GALLERY} and instr(lower(y.name),:{key}))"
            args[key] = t
            if t.isdigit():
                args["exact"] = numkey(t)
                part += " or a.numkey=:exact"
                order = "(a.numkey=:exact) desc," + order
            w.append("(" + part + ")")
    where = JOIN + " where " + " and ".join(w)
    aggregate = " group by a.id" if q.get("aggregate") else ""
    if ids:
        return [
            r[0]
            for r in c.execute(
                "select p.id" + where + aggregate + " order by " + order + ",p.id", args
            )
        ]
    count = val(
        c,
        ("select count(distinct a.id)" if aggregate else "select count(*)") + where,
        args,
    )
    args.update(
        limit=min(120, max(1, int(q.get("limit", 48)))),
        start=max(0, int(q.get("start", 0))),
    )
    sql = f"""select p.id,p.rev,a.rev cardRev,p.card,p.code,p.state,p.favorite,p.owned,p.info->>'label' label,p.info->>'location' location,
    p.info->>'condition' condition,a.title,a.series,a.number,a.kind,a.info->>'date' date,a.info->>'authors' authors,
    e.low,e.high,e.currency,e.created estimate_updated,p.info->>'paidUpdatedAt' paid_updated,
    {ESTIMATE_KIND_SQL} as estimate_kind,f.id photo,b.status,o.name,o.path,o.hash,f.role,
    (select count(*) from photos z where z.copy=p.id and z.detached=0) images,
    (select count(*) from copies s where s.card=a.id and s.state in ('pending','confirmed')) siblings,
    (select count(*) from occurrences z where z.hash=o.hash) twins,
    json_array_length(o.proposal,'$.warnings') warnings """
    return {
        "total": count,
        "items": rows(
            c,
            "with page as materialized (select p.id"
            + where
            + aggregate
            + " order by "
            + order
            + ",p.id limit :limit offset :start) "
            + sql
            + JOIN
            + " where p.id in page order by "
            + order
            + ",p.id",
            args,
        ),
    }


def stats(c):
    obj = one(
        c,
        """select count(*) total,count(distinct card) cards,count(distinct case when kind='book' then card end) books,
    count(*) filter(where state='confirmed' and owned) confirmed,count(*) filter(where state='pending') pending,
    count(*) filter(where kind='art') art,count(*) filter(where kind='coin') coin,
    count(*) filter(where favorite) favorites from copies p join cards a on a.id=p.card where """
        + ACTIVE,
    )
    obj.update(
        trash=val(c, "select count(*) from copies where state='trash'"),
        occurrences=val(c, "select count(*) from occurrences"),
        blobs=val(c, "select count(*) from blobs"),
        size=val(c, "select coalesce(sum(bytes),0) from blobs"),
        images=val(
            c,
            "select count(*) from photos f join copies p on p.id=f.copy where f.detached=0 and "
            + ACTIVE,
        ),
    )
    obj["values"] = rows(
        c,
        """select currency, count(*) valued, sum(low) low, sum(high) high,
           count(*) filter(where low=high) exact_count,
           count(*) filter(where low<high) range_count
           from estimates e join copies p on p.id=e.copy
           where current=1 and p.state='confirmed' and owned
           and low is not null and high is not null group by currency""",
    )
    return obj


def analytics(c):
    """One current observation per physical copy, independent of gallery size."""
    data = rows(
        c,
        f"""select p.id, p.code, p.state, a.kind, a.title, a.number, a.series,
                   coalesce(a.info->>'publisher','') publisher,
                   {CONDITION} as condition,
                   e.low, e.high, {ESTIMATE_KIND_SQL} as estimate_kind,
                   case when e.low is not null or e.high is not null then e.created end as estimated,
                   p.info->>'paid' paid, p.info->>'paidUpdatedAt' as paid_updated,
                   coalesce(e.currency, p.info->>'paidCurrency', 'EUR') as currency
            from copies p join cards a on a.id=p.card
            left join estimates e on e.copy=p.id and e.current=1
            where {ACTIVE} and p.owned=1 order by p.id""",
    )
    for row in data:
        row["paid"] = cents(row["paid"])
    return data


def facets(c):
    out = {}
    for key, col in {
        "series": "a.series",
        "authors": "a.info->>'authors'",
        "cycle": "a.info->>'cycle'",
        "publisher": "a.info->>'publisher'",
        "genre": "a.info->>'genre'",
        "condition": CONDITION,
        "folder": "substr(o.path,1,length(o.path)-length(o.name))",
    }.items():
        out[key] = [
            x[0]
            for x in c.execute(
                f"select distinct {col}"
                + JOIN
                + " where "
                + ACTIVE
                + " order by 1 collate nocase"
            )
            if x[0]
        ]
    out["batches"] = rows(c, "select id,created from batches order by created desc")
    return out


def collections(c):
    # Count copies before joining their galleries. The first readable front
    # can be a secondary photo and need not be the first file imported.
    return rows(
        c,
        f"""with active_books as materialized (
                select p.id as copy, a.id as card, a.series, a.number, a.numkey, a.sortkey,
                       a.info->>'gcdSeries' gcd, a.info->>'wikidataSeries' wikidata
                from copies p join cards a on p.card=a.id
                where {ACTIVE} and a.kind='book'
            ), totals as (
                select series, count(*) total, count(distinct card) cards,
                       case when count(distinct gcd)=1 then min(gcd) end gcd,
                       case when count(distinct wikidata)=1 then min(wikidata) end wikidata,
                       count(distinct nullif(numkey,'')) numbers,
                       count(*) filter(where number='') missing
                from active_books group by series
            ), candidates as (
                select a.series,f.id photo,a.number cover_number,f.role cover_role,
                       row_number() over (
                           partition by a.series order by
                           (lower(trim(f.role)) in ('front','fronte','cover','copertina')) desc,
                           (a.number=''), a.sortkey, f.cover desc, f.position, f.id
                       ) ranking
                from active_books a
                join photos f on f.copy=a.copy and f.detached=0
                join occurrences o on o.id=f.occurrence
                join blobs b on b.hash=o.hash and b.status='ok'
            )
            select t.*, c.photo,c.cover_number,c.cover_role
            from totals t left join candidates c on c.series=t.series and c.ranking=1
            order by (t.series=''), t.series collate nocase,t.series""",
    )


def bulk(c, d):
    ids = d["ids"]
    group = selected(c, ids)
    op = d["action"]
    check(
        all(
            x["state"] in (["trash"] if op == "restore" else ["confirmed", "pending"])
            for x in group
        ),
        "Alcuni oggetti non sono più disponibili",
    )
    word = {
        "confirm": "state='confirmed'",
        "trash": "previous=state,state='trash'",
        "restore": "state=previous,previous=null",
        "ignore": "info=json_set(info,'$.ignored',1)",
        "favorite": "favorite=1",
    }
    if op in word:
        c.execute(
            "update copies set "
            + word[op]
            + ",rev=rev+1,updated=? where id in (select value from json_each(?))",
            (now(), js(ids)),
        )
    elif op == "edit":
        change = d["values"]
        check(
            change
            and change.keys()
            <= {
                "series",
                "kind",
                "authors",
                "role",
                "tags",
                "location",
                "condition",
                "publisher",
                "cycle",
            },
            "Campi non modificabili in blocco",
        )
        shared = set(change) & set(CARD)
        remap = {}
        for i in ids:
            row = current(c, i)
            data = row["data"] | change
            cid = row["card"]
            if shared and cid not in remap:
                others = val(
                    c,
                    "select count(*) from copies where card=? and state in ('pending','confirmed') and id not in (select value from json_each(?))",
                    (cid, js(ids)),
                )
                remap[cid] = card(c, data, None if others else cid)
            copy(c, remap.get(cid, cid), data, i)
            if "role" in change:
                c.execute(
                    "update photos set role=? where copy=? and detached=0",
                    (change["role"], i),
                )
    else:
        raise ValueError("Azione non disponibile")
    return {"count": len(ids)}
