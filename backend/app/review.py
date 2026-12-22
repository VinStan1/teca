"""Proposte locali. Nessun collegamento viene creato per inferenza."""

import json, re
from pathlib import PurePosixPath
from .db import setting, save, rows, val
from .catalog import check, card, touch
from .parser import parse, norm
from .query import JOIN, ACTIVE


def infer(path, rules, aliases):
    p = parse(path, rules)
    if p["series"] and p["series"] in aliases:
        old = p["series"]
        p["series"] = aliases[old]
        p["evidence"]["series"] = dict(
            rule="Alias confermato", fragment=old, confidence="alta"
        )
    return p


def propose(c, d):
    old = d.get("source", "").strip()
    new = d.get("destination", "").strip()
    is_alias = d["action"].startswith("alias")
    aliases = setting(c, "aliases", {})
    rules = setting(c, "rules", {})
    if is_alias:
        check(
            old and new and old != new and new not in aliases,
            "Scegli una collana diversa e un nome definitivo.",
        )
        selected = rows(
            c,
            """select a.id,a.info,a.title,count(*) n from cards a join copies p on p.card=a.id
            where a.series=? and a.kind='book' and """
            + ACTIVE
            + " group by a.id",
            (old,),
        )
        changes = [
            dict(card=a["id"], values={"series": new}, title=a["title"], n=a["n"])
            for a in selected
        ]
    else:
        selected = rows(
            c,
            """select a.id,a.info,a.title,p.id as item,o.path,f.id as photo,f.role
            from copies p join cards a on a.id=p.card join photos f on f.copy=p.id join occurrences o on o.id=f.occurrence
            where p.state='pending' and p.rev=1 and a.rev=1 and f.detached=0 and not exists
            (select 1 from copies t where t.card=a.id and t.id!=p.id)""",
        )
        changes = []
        for a in selected:
            p = infer(a["path"], rules, aliases)
            data = json.loads(a["info"])
            v = {
                k: p[k]
                for k in (
                    "kind",
                    "series",
                    "number",
                    "page",
                    "title",
                    "edition",
                    "variant",
                )
                if p[k] != data.get(k, "")
            }
            if p["role"] != a["role"]:
                v["role"] = p["role"]
            if v:
                changes.append(
                    dict(
                        card=a["id"],
                        values=v,
                        title=a["title"],
                        n=1,
                        photo=a["photo"],
                        item=a["item"],
                        proposal=p,
                    )
                )
    count = sum(x["n"] for x in changes)
    if d["action"].endswith("Apply"):
        check(count == d.get("count"), "Il risultato è cambiato. Ripeti l'anteprima.")
        for x in changes:
            cid = x["card"]
            data = json.loads(val(c, "select info from cards where id=?", (cid,)))
            card(c, data | x["values"], cid)
            if not is_alias:
                c.execute(
                    "update photos set role=? where id=?",
                    (x["proposal"]["role"], x["photo"]),
                )
                touch(c, x["item"])
        if is_alias:
            aliases = {k: new if v == old else v for k, v in aliases.items()}
            aliases[old] = new
            save(c, "aliases", aliases)
    return dict(
        count=count,
        changes=[{k: x[k] for k in ("title", "values", "n")} for x in changes],
    )


def suggestions(c, r):
    if json.loads(r["info"]).get("ignored"):
        return []
    first = next((x for x in r["photos"] if x["cover"]), None)
    if not first:
        return []
    data = r["data"]
    name = PurePosixPath(first["path"])
    stem = norm(name.stem)
    seq = re.match(r"^(.*?)(\d+)$", stem)
    args = {
        "h": first["hash"],
        "s": data.get("series", ""),
        "i": r["id"],
        "c": r["card"],
        "folder": str(name.parent) + "/",
        "kind": r["kind"],
    }
    choices = rows(
        c,
        """select p.id,p.code,p.card,a.title,a.series,a.numkey,f.id photo,f.role,o.hash,o.path,b.status
      """
        + JOIN
        + " where "
        + ACTIVE
        + """ and p.id!=:i and p.card!=:c and a.kind=:kind
      and (o.hash=:h or (a.series=:s and a.series!='' and a.numkey=(select numkey from cards where id=:c))
        or substr(o.path,1,length(o.path)-length(o.name))=:folder)
      order by (o.hash=:h) desc,(a.series=:s and a.numkey=(select numkey from cards where id=:c)) desc,abs(p.id-:i) limit 60""",
        args,
    )
    result = []
    key = val(c, "select numkey from cards where id=?", (r["card"],))
    for x in choices:
        similar = norm(PurePosixPath(x["path"] or "").stem)
        other = re.match(r"^(.*?)(\d+)$", similar)
        if x["hash"] == first["hash"]:
            score, reason = 0, "Foto identica · SHA-256"
        elif (
            args["s"]
            and x["series"] == args["s"]
            and data.get("number")
            and x["numkey"] == key
        ):
            if {x["role"], first["role"]} == {"fronte", "retro"}:
                score, reason = 1, "Possibile fronte e retro"
            else:
                score, reason = 2, "Stessa collana e numero"
        elif (
            seq
            and other
            and seq[1] == other[1]
            and abs(int(seq[2]) - int(other[2])) <= 1
        ):
            score, reason = 4, "Sequenza fotografica · indizio debole"
        elif (
            len(stem) > 5
            and (similar.startswith(stem) or stem.startswith(similar))
            and similar
        ):
            score, reason = 3, "Nome simile · indizio debole"
        else:
            continue
        result.append({**x, "score": score, "reason": reason})
    return sorted(result, key=lambda x: x["score"])[:12]
