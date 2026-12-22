"""Preview, apply and undo a confirmed series correction in one transaction."""

import hashlib
import json
import re
from pydantic import BaseModel, ConfigDict, Field
from .catalog import card, check
from .db import js, now, rows, setting, save, uid

META = ("publisher", "genre", "language", "format", "gcdSeries", "wikidataSeries")
HISTORY = "lastSeriesChange"


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(max_length=12000)
    destination: str = Field(min_length=1, max_length=12000)
    values: dict[str, str] = {}
    replace: list[str] = []
    exclude: list[int] = []
    alias: bool = False


class Approval(Plan):
    token: str
    approve: bool
    join: bool = False


class UndoSeries(BaseModel):
    key: str


def snapshot(c, name):
    return rows(
        c,
        """select a.id,a.rev,a.info,a.title,a.number,count(*) copies,
                sum(p.state='pending') pending, group_concat(p.id) members
                from cards a join copies p on p.card=a.id
                where a.kind='book' and a.series=? and p.state in ('pending','confirmed')
                group by a.id order by (a.number=''),a.sortkey,a.id""",
        (name,),
    )


def aliases_after(aliases, old, new, remember):
    after = aliases.copy()
    if old == new:
        return after
    if new in aliases:
        check(
            aliases[new] == old,
            "Il nome scelto è un alias di un'altra collana. Usa il nome definitivo.",
        )
        del after[new]
    if remember:
        after = {k: new if v == old else v for k, v in after.items()}
        after[old] = new
    return after


def prepare(c, plan: Plan):
    old = plan.source
    new = plan.destination.strip()
    check(
        new and (len(new) <= 400 or new == old),
        "Inserisci il nome della collana (massimo 400 caratteri).",
    )
    check(
        set(plan.values) <= set(META) and set(plan.replace) <= set(META),
        "Campo della collana non valido.",
    )
    values = {k: v.strip() for k, v in plan.values.items() if v.strip()}
    check(
        all(len(v) <= 400 for v in values.values()), "Un campo supera i 400 caratteri."
    )
    for key, pattern in (
        ("gcdSeries", r"[1-9]\d{0,9}"),
        ("wikidataSeries", r"Q[1-9]\d{0,11}"),
    ):
        if key in values:
            check(
                re.fullmatch(pattern, values[key]),
                "Identificativo catalogo non valido.",
            )
    source = snapshot(c, old)
    check(source, "La collana non è più disponibile. Ricarica l'elenco.")
    excluded = set(plan.exclude)
    check(
        excluded <= {x["id"] for x in source}, "Selezione cambiata. Ripeti l'anteprima."
    )
    check(
        not plan.alias or (old and old != new and not excluded),
        "Puoi ricordare il nome solo rinominando l'intera collana.",
    )
    aliases = setting(c, "aliases", {})
    future = aliases_after(aliases, old, new, plan.alias)
    target = snapshot(c, new) if old != new else []
    changes = []
    result = []
    totals = {"cards": 0, "copies": 0, "pending": 0, "protected": 0, "overwrites": 0}
    for x in source:
        info = json.loads(x["info"])
        edits = {}
        kept = {}
        if old != new:
            edits["series"] = [old, new]
        for k, v in values.items():
            previous = info.get(k, "")
            if previous == v:
                continue
            if previous and k not in plan.replace:
                kept[k] = previous
            else:
                edits[k] = [previous, v]
        if x["id"] not in excluded:
            totals["protected"] += len(kept)
            if edits:
                totals["cards"] += 1
                totals["copies"] += x["copies"]
                totals["pending"] += x["pending"]
                totals["overwrites"] += sum(
                    bool(vals[0]) for k, vals in edits.items() if k != "series"
                )
                changes.append((x, info, edits))
        result.append(
            dict(
                id=x["id"],
                title=x["title"],
                number=x["number"],
                copies=x["copies"],
                pending=x["pending"],
                edits=edits,
                kept=kept,
            )
        )
    # Bind approval to the form, exact membership, card revisions and alias
    # table. Recompute under the write lock to reject a stale preview.
    digest = hashlib.sha256(
        js(
            [
                setting(c, "uuid"),
                old,
                new,
                sorted(values.items()),
                sorted(plan.replace),
                sorted(excluded),
                plan.alias,
                aliases,
                source,
                target,
            ]
        ).encode()
    ).hexdigest()
    public = dict(
        **totals,
        source=old,
        destination=new,
        rows=result,
        token=digest,
        existing=len(target),
        alias=plan.alias,
        removedAlias=new in aliases and new not in future,
    )
    return public, changes, aliases, future


def preview(c, plan: Plan):
    return prepare(c, plan)[0]


def history(c):
    return (setting(c, HISTORY) or {}).get("summary")


def apply(c, plan: Approval):
    report, changes, aliases, future = prepare(c, plan)
    check(
        plan.approve and plan.token == report["token"],
        "La proposta o l'archivio sono cambiati. Ripeti l'anteprima.",
    )
    check(changes, "Nessuna modifica da applicare.")
    check(
        not report["existing"] or plan.join,
        "Conferma il raggruppamento con la collana già presente.",
    )
    before = []
    for x, info, edits in changes:
        cid = x["id"]
        before.append(
            [cid, x["rev"] + 1, x["members"], {k: info.get(k) for k in edits}]
        )
        card(c, info | {k: v[1] for k, v in edits.items()}, cid)
    if future != aliases:
        save(c, "aliases", future)
    old, new = report["source"], report["destination"]
    follow = bool(old and old != new and not plan.exclude and setting(c, "last") == old)
    if follow:
        save(c, "last", new)
    summary = {k: report[k] for k in ("destination", "source", "copies", "cards")}
    summary.update(key=uid(), created=now())
    delta = {
        k: [aliases.get(k), future.get(k)]
        for k in sorted(aliases.keys() | future.keys())
        if aliases.get(k) != future.get(k)
    }
    save(
        c,
        HISTORY,
        {"summary": summary, "before": before, "delta": delta, "follow": follow},
    )
    return summary


def undo_series(c, key):
    event = setting(c, HISTORY)
    check(
        event and key == event["summary"]["key"], "Aggiornamento non più annullabile."
    )
    summary = event["summary"]
    aliases = setting(c, "aliases", {})
    snapshots = {x["id"]: x for x in snapshot(c, summary["destination"])}
    msg = "Una scheda o un alias è cambiato dopo l'operazione. Per conservare le modifiche successive non posso annullarla."
    for k, (old, new) in event["delta"].items():
        check(aliases.get(k) == new, msg)
        if old is None:
            aliases.pop(k, None)
        else:
            aliases[k] = old
    check(not any(v in aliases for v in aliases.values()), msg)
    for cid, rev, members, values in event["before"]:
        check(
            cid in snapshots
            and snapshots[cid]["rev"] == rev
            and snapshots[cid]["members"] == members,
            msg,
        )
    for cid, rev, members, values in event["before"]:
        info = json.loads(snapshots[cid]["info"])
        for k, v in values.items():
            if v is None:
                info.pop(k, None)
            else:
                info[k] = v
        card(c, info, cid)
    if event["delta"]:
        save(c, "aliases", aliases)
    if event["follow"] and setting(c, "last") == summary["destination"]:
        save(c, "last", summary["source"])
    save(c, HISTORY, None)
    return summary
