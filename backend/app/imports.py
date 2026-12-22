import os, hashlib, stat, json
from collections import Counter
from pathlib import Path
from .db import SOURCE, db, setting, one, js, now, uid, put, read
from .media import stage, register, enough
from .parser import suggestions
from .review import infer
from .catalog import check
from .query import bulk

EXT = set(
    "jpg jpeg jpe jfif png webp bmp tif tiff gif avif heic heif jp2 jxl dng raw cr2 psd ico tga pcx".split()
)


def analyze(rules=None, source=SOURCE, step=lambda *a: None, aliases=None):
    found = []
    folders = {}
    errors = []
    skipped = 0
    types = Counter()

    def visit(path):
        nonlocal skipped
        rel = path.relative_to(source).as_posix()
        folders[rel] = {
            "path": rel,
            "count": 0,
            "size": 0,
            "unresolved": 0,
            "examples": [],
        }
        folder = folders[rel]
        try:
            entries = sorted(os.scandir(path), key=lambda x: x.name.casefold())
        except OSError:
            errors.append(rel)
            return
        for entry in entries:
            p = Path(entry.path)
            try:
                if entry.is_symlink() or entry.stat(
                    follow_symlinks=False
                ).st_mode & 0o170000 not in (stat.S_IFDIR, stat.S_IFREG):
                    skipped += 1
                elif entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() not in (
                        "$recycle.bin",
                        "system volume information",
                        ".teca",
                    ):
                        visit(p)
                elif p.suffix.lower().lstrip(".") in EXT:
                    name = p.relative_to(source).as_posix()
                    size = entry.stat().st_size
                    parsed = infer(name, rules, aliases or {})
                    item = dict(path=name, size=size, **parsed)
                    found.append(item)
                    folder["count"] += 1
                    folder["size"] += size
                    folder["unresolved"] += int(parsed["kind"] == "unknown")
                    if len(folder["examples"]) < 3:
                        folder["examples"].append(item)
                    types[parsed["kind"]] += 1
                    if len(found) % 100 == 0:
                        step(len(found), 0)
                else:
                    skipped += 1
            except OSError:
                errors.append(p.relative_to(source).as_posix())

    visit(source)
    return {
        "created": now(),
        "total": len(found),
        "bytes": sum(x["size"] for x in found),
        "missing": sum(1 for x in found if not x["number"]),
        "matches": suggestions(found),
        "types": dict(types),
        "skipped": skipped,
        "errors": errors,
        "folders": list(folders.values()),
        "items": found,
    }


def inspect(root, step):
    with db(root) as c:
        rules = setting(c, "rules", {})
        aliases = setting(c, "aliases", {})
    report = analyze(rules, step=step, aliases=aliases)
    report["source_id"] = os.getenv("TECA_SOURCE_ID", "primary")
    put(root / "analysis.json", report)
    report.pop("items")
    return report


def preview_page(root, offset=0):
    report = read(root / "analysis.json", {})
    items = report.pop("items", [])
    return {**report, "items": items[offset : offset + 50]}


def safe_file(source, name):
    f = source
    for part in Path(name).parts:
        check(part not in ("..", ".", "/"), "Percorso non consentito")
        f = f / part
        check(not f.is_symlink(), "Collegamento escluso")
    check(
        f.resolve().is_relative_to(source.resolve()) and f.is_file(),
        "File non disponibile",
    )
    return f


def import_all(
    root, step, batch=None, only_errors=False, source=SOURCE, source_id=None
):
    source_id = source_id or os.getenv("TECA_SOURCE_ID", "primary")
    report = read(root / "analysis.json")
    check(report and report.get("items"), "Analizza prima una cartella con immagini")
    check(
        report.get("source_id", source_id) == source_id,
        "Sorgente diversa. Esegui una nuova analisi.",
    )
    signature = hashlib.sha256(
        js([source_id, [(x["path"], x["size"]) for x in report["items"]]]).encode()
    ).hexdigest()
    batch = batch or uid()
    with db(root) as c:
        old = one(c, "select summary from batches where id=?", (batch,))
        known = {
            (r[0], r[1])
            for r in c.execute(
                "select pathkey,hash from occurrences where source=?", (source_id,)
            )
        }
        if setting(c, "detachedSource", False):
            raise ValueError("Riassocia prima la sorgente al profilo ripristinato")
    result = (
        json.loads(old["summary"])
        if old
        else dict(
            id=batch,
            total=report["total"],
            new=0,
            version=0,
            unchanged=0,
            repeated=0,
            placeholders=0,
            failed=[],
            completed=0,
            skipped=report["skipped"],
            errors=report["errors"],
            matches=report["matches"],
            created=now(),
            signature=signature,
        )
    )
    check(
        not old
        or result["total"] == report["total"]
        and result.get("signature", signature) == signature,
        "Analisi cambiata, avvia un nuovo lotto",
    )
    pending = report["items"][result["completed"] :]
    if only_errors:
        names = {x["path"] for x in result["failed"]}
        pending = [x for x in report["items"] if x["path"] in names]
        result["completed"] -= len(pending)
        result["failed"] = []
    total = sum(x["size"] for x in pending)
    enough(root, total + len(pending) * 400000)

    def progress():
        step(result["completed"], result["total"], result)

    progress()
    for pos in range(0, len(pending), 10):
        group = []
        for item in pending[pos : pos + 10]:
            name = item["path"]
            try:
                path = safe_file(source, name)
                initial = path.stat()
                key = name.casefold()
                with path.open("rb") as stream:
                    if (
                        known
                        and (key, hashlib.file_digest(stream, "sha256").hexdigest())
                        in known
                    ):
                        prepared = None
                    else:
                        stream.seek(0)
                        prepared = stage(root, stream)
                after = path.stat()
                check(
                    (initial.st_size, initial.st_mtime_ns)
                    == (after.st_size, after.st_mtime_ns),
                    "File modificato durante la lettura",
                )
                group.append((item, prepared))
            except (OSError, ValueError) as e:
                result["failed"].append(
                    {
                        "path": name,
                        "error": str(e)
                        if isinstance(e, ValueError)
                        else "Lettura o copia non riuscita",
                    }
                )
        with db(root, True) as c:
            for item, prepared in group:
                if prepared:
                    outcome, rep, bad = register(
                        c, source_id, item["path"], batch, item, prepared
                    )
                    result["repeated"] += int(rep)
                    result["placeholders"] += int(bad)
                else:
                    outcome = "unchanged"
                result[outcome] += 1
            result["completed"] = (
                result["new"]
                + result["version"]
                + result["unchanged"]
                + len(result["failed"])
            )
            c.execute(
                "insert or replace into batches values(?,?,?)",
                (batch, result["created"], js(result)),
            )
        progress()
    return result


def undo_batch(c, id):
    items = [
        x[0]
        for x in c.execute(
            """select distinct p.id from copies p join photos f on f.copy=p.id join occurrences o on o.id=f.occurrence join cards a on p.card=a.id where o.batch=? and p.state='pending' and p.rev=1 and a.rev=1""",
            (id,),
        )
    ]
    if items:
        bulk(c, {"ids": items, "action": "trash"})
    return {"count": len(items)}
