from pathlib import Path
from datetime import datetime
import stat, zipfile, sqlite3, tempfile, json, re, shutil, csv, io
from .db import HOME, BACK, VERSION, SCHEMA, js, now, uid, db, rows, val, save, put
from .catalog import check, ESTIMATE_KIND_SQL
from .media import original, preview, digest, enough
from .query import find, stats


def entry(h):
    check(re.fullmatch("[a-f0-9]{64}", h), "Identificatore file non valido")
    return "originals/" + h[:2] + "/" + h


def counts(c):
    return {
        t: val(c, "select count(*) from " + t)
        for t in (
            "cards",
            "copies",
            "photos",
            "occurrences",
            "blobs",
            "estimates",
            "events",
            "relations",
            "batches",
        )
    }


def target(kind):
    dest = BACK / f"Teca_{kind}_{datetime.now():%Y-%m-%d_%H%M%S}.zip"
    if dest.exists():
        dest = dest.with_stem(dest.stem + "_" + uid()[:6])
    return dest


def package(name):
    check(
        re.fullmatch(r"Teca_backup_[0-9a-f_-]+\.zip", name or "")
        and not (BACK / name).is_symlink(),
        "Seleziona un backup nella cartella configurata",
    )
    return BACK / name


def snapshot(root, path):
    with sqlite3.connect(root / "catalog.sqlite") as src, sqlite3.connect(path) as dst:
        src.backup(dst)
    src.close()
    dst.close()


def integrity(c):
    check(
        val(c, "pragma integrity_check") == "ok"
        and not c.execute("pragma foreign_key_check").fetchone(),
        "Database danneggiato o riferimenti mancanti",
    )
    check(
        val(c, "select version_num from alembic_version") == SCHEMA,
        "Schema non supportato",
    )


def backup(root, step):
    dest = target("backup")
    tmp = dest.with_suffix(".part")
    with db(root) as c:
        summary = counts(c)
        files = rows(c, "select hash,bytes from blobs")
        size = sum(x["bytes"] for x in files) + (root / "catalog.sqlite").stat().st_size
    enough(BACK, size * 1.02)
    enough(root, size * (2.1 if root.stat().st_dev == BACK.stat().st_dev else 1.1))
    manifest = {
        "format": 1,
        "version": VERSION,
        "schema": SCHEMA,
        "created": now(),
        "counts": summary,
        "files": {},
    }
    with tempfile.TemporaryDirectory(dir=root / "tmp") as work:
        work = Path(work)
        snap = work / "catalog.sqlite"
        snapshot(root, snap)
        guide = work / "RIPRISTINO.txt"
        guide.write_text(
            "Avvia Teca e colloca questo ZIP integro nella cartella dei backup. Usa Backup e impostazioni → Verifica backup → Ripristina come nuovo archivio. Non servono le scansioni di partenza.",
            encoding="utf-8",
        )
        try:
            with zipfile.ZipFile(tmp, "x", allowZip64=True) as z:

                def store(file, name, h):
                    manifest["files"][name] = {"size": file.stat().st_size, "sha256": h}
                    z.write(file, name)

                store(snap, "catalog.sqlite", digest(snap))
                store(guide, "RIPRISTINO.txt", digest(guide))
                for i, x in enumerate(files):
                    h = x["hash"]
                    store(original(root, h), entry(h), h)
                    step(i + 1, 2 * len(files))
                z.writestr("manifest.json", js(manifest))
            result = validate(
                root, tmp, lambda i, n: step(len(files) + i, len(files) + n)
            )
            check(not dest.exists(), "Nome già presente")
            tmp.rename(dest)
            result.update(file=dest.name, verified=now())
            put(root / "verified.json", result)
            return result
        finally:
            tmp.unlink(missing_ok=True)


def validate(root, file, step, restore=False):
    check(file.is_file(), "Archivio non trovato")
    with zipfile.ZipFile(file) as z, tempfile.TemporaryDirectory(dir=HOME) as stage:
        work = Path(stage)
        names = set()
        for e in z.infolist():
            n = e.filename
            check(
                n == e.orig_filename
                and n not in names
                and not (e.flag_bits & 1)
                and stat.S_IFMT(e.external_attr >> 16) in (0, stat.S_IFREG)
                and (
                    n in ("catalog.sqlite", "RIPRISTINO.txt", "manifest.json")
                    or re.fullmatch("originals/[a-f0-9]{2}/[a-f0-9]{64}", n)
                ),
                "Archivio con percorsi non validi, duplicati o collegamenti",
            )
            names.add(n)
        check(
            {"manifest.json", "catalog.sqlite", "RIPRISTINO.txt"} <= names
            and z.getinfo("manifest.json").file_size < 100_000_000,
            "Manifest mancante o troppo grande",
        )
        m = json.loads(z.read("manifest.json"))
        check(
            m["format"] == 1 and m["schema"] == SCHEMA and m["version"] == VERSION,
            "Versione backup non compatibile",
        )
        check(
            set(m["files"]) == names - {"manifest.json"}, "Elenco dei file incompleto"
        )
        size = sum(x.file_size for x in z.infolist())
        enough(HOME, size * (1.9 if restore else 1.02))
        for sub in ("cache", "tmp", "originals"):
            (work / sub).mkdir()
        for i, (name, meta) in enumerate(m["files"].items()):
            path = work / name
            check(
                meta["size"] == z.getinfo(name).file_size, "Dimensione inattesa " + name
            )
            path.parent.mkdir(exist_ok=True)
            with z.open(name) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            check(
                path.stat().st_size == meta["size"] and digest(path) == meta["sha256"],
                "Verifica fallita per " + name,
            )
            step(i + 1, len(m["files"]))
        with db(root) as c:
            expected = rows(
                c,
                "select name,type,sql from sqlite_master where name not like 'sqlite_%' order by name",
            )
        with db(work) as c:
            check(
                rows(
                    c,
                    "select name,type,sql from sqlite_master where name not like 'sqlite_%' order by name",
                )
                == expected,
                "Schema SQLite non riconosciuto",
            )
            integrity(c)
            summary = counts(c)
            check(summary == m["counts"], "Conteggi non coerenti")
            files = rows(c, "select hash,bytes from blobs")
            check(len(files) + 2 == len(m["files"]), "Numero di originali errato")
            for x in files:
                h = x["hash"]
                check(
                    m["files"].get(entry(h)) == {"sha256": h, "size": x["bytes"]},
                    "Originale mancante " + h[:12],
                )
            result = {
                "file": file.name,
                "counts": summary,
                "verified": now(),
                "stats": stats(c),
            }
        if restore:
            with db(work, True) as c:
                save(c, "uuid", uid())
                save(c, "detachedSource", True)
            for i, x in enumerate(files):
                preview(work, x["hash"])
                step(i + 1, len(files))
            profile = "restored-" + uid()[:10]
            (work / "RIPRISTINO.txt").unlink()
            work.rename(HOME / profile)
            result["profile"] = profile
        return result


def audit(root, step, regen=False):
    with db(root) as c:
        integrity(c)
        files = rows(c, "select * from blobs")
    damaged = []
    keys = set()
    for i, x in enumerate(files):
        h = x["hash"]
        keys.add(h)
        path = original(root, h)
        if not path.is_file() or digest(path) != h:
            damaged.append(h)
        elif regen:
            preview(root, h, True)
        step(i + 1, len(files))
    return {
        "damaged": damaged,
        "checked": len(files),
        "orphans": sum(p.name not in keys for p in (root / "originals").glob("*/*")),
        "temporaries": sum(1 for _ in (root / "tmp").iterdir()),
    }


def safe_cell(v):
    if isinstance(v, str) and (
        v.lstrip().startswith(("=", "+", "-", "@")) or v.startswith(("\t", "\n", "\r"))
    ):
        return "'" + v
    return v


def export(root, step, filters=None, images=False, fmt="both"):
    dest = target("export")
    tmp = dest.with_suffix(".part")
    with db(root) as c:
        ids = (
            find(c, filters, True)
            if filters
            else [x[0] for x in c.execute("select id from copies")]
        )
        c.execute("create temp table chosen(id integer primary key)")
        c.executemany("insert into chosen values(?)", [(x,) for x in ids])
        tables = {}
        tables["copie"] = rows(c, "select * from copies where id in chosen")
        tables["schede"] = rows(
            c,
            "select * from cards"
            + (
                " where id in (select card from copies where id in chosen) or id in (select dst from relations where src in (select card from copies where id in chosen)) or id in (select src from relations where dst in (select card from copies where id in chosen))"
                if filters
                else ""
            ),
        )
        tables["stime"] = rows(
            c,
            f"select e.*, {ESTIMATE_KIND_SQL} as estimate_kind from estimates e where copy in chosen",
        )
        tables["collegamenti"] = rows(
            c,
            "select * from relations"
            + (
                " where src in (select card from copies where id in chosen) or dst in (select card from copies where id in chosen)"
                if filters
                else ""
            ),
        )
        tables["immagini"] = rows(c, "select * from photos where copy in chosen")
        tables["provenienza"] = rows(
            c,
            "select o.*,b.* from occurrences o join blobs b using(hash) where o.id in (select occurrence from photos where copy in chosen)",
        )
        tables["autori"] = [
            {"card": a["id"], "author": name.strip()}
            for a in tables["schede"]
            for name in json.loads(a["info"]).get("authors", "").split(",")
            if name.strip()
        ]
        for table in ("schede", "copie"):
            for row in tables[table]:
                row.update(
                    {"campo_" + k: v for k, v in json.loads(row.pop("info")).items()}
                )
    try:
        with zipfile.ZipFile(tmp, "x", allowZip64=True) as z:
            if images:
                for i, x in enumerate(tables["provenienza"]):
                    ext = re.sub("[^a-z0-9]", "", (x["format"] or "bin").lower())[:10]
                    x["portable"] = f"immagini/{x['id']}.{ext}"
                    z.write(original(root, x["hash"]), x["portable"])
                    step(i + 1, len(tables["provenienza"]))
            if fmt != "csv":
                z.writestr("catalogo.json", js(tables))
            if fmt != "json":
                for name, table in tables.items():
                    stream = io.StringIO()
                    fields = list(dict.fromkeys(k for row in table for k in row)) or [
                        "id"
                    ]
                    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";")
                    writer.writeheader()
                    writer.writerows(
                        {k: safe_cell(v) for k, v in row.items()} for row in table
                    )
                    z.writestr(name + ".csv", stream.getvalue().encode("utf-8-sig"))
        tmp.rename(dest)
        return {"file": dest.name, "copies": len(ids)}
    finally:
        tmp.unlink(missing_ok=True)
