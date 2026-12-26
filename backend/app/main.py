from contextlib import asynccontextmanager
import os, json, threading, shutil, re, sqlite3
from pathlib import Path
from fastapi import FastAPI, Request, UploadFile, HTTPException, Form
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from .db import (
    HOME,
    MODE,
    BACK,
    LOCK,
    uid,
    base,
    active,
    read,
    put,
    db,
    init,
    now,
    rows,
    one,
    setting,
    save,
    logger,
)
from .catalog import (
    check,
    detail,
    save_item,
    relate,
    card,
    group,
    undo,
    gallery,
    current,
)
from .query import stats, find, facets, collections, bulk, analytics
from .review import propose, suggestions
from . import market, series_edit, sources
from .lan import Settings, network
from .parser import parse
from .media import stage, register, original, cache, preview, full_image
from .imports import inspect, preview_page, import_all, undo_batch
from .backups import backup, validate, export, audit, package

job = {}
stop = threading.Event()


def persist(root):
    put(root / "job.json", job)


def loadjob():
    global job
    job = read(base() / "job.json", {})
    if job.get("status") == "running":
        job["status"] = "paused"
        persist(base())


@asynccontextmanager
async def lifespan(app):
    init()
    loadjob()
    network.init(app)
    yield
    network.stop()
    stop.set()


api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
P = "/api/v1"


@api.middleware("http")
async def local(request: Request, call_next):
    response = await dispatch(request, call_next)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    # A form POST needs a concrete same-origin Origin for the login check.
    response.headers["Referrer-Policy"] = "same-origin" if request.scope.get("teca_lan") else "no-referrer"
    response.headers["Cache-Control"] = (
        "no-store" if request.scope.get("teca_lan") or "/media/" not in request.url.path else "private, max-age=3600"
    )
    return response


async def dispatch(request: Request, call_next):
    host = request.headers.get("host", "")
    if request.scope.get("teca_lan"):
        denied = network.authorize(request)
        if denied is not None:
            return denied
        if request.state.access == "login":
            return await call_next(request)
    else:
        request.state.access = "local"
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response(status_code=403)
        if not re.fullmatch(r"(?:localhost|127\.0\.0\.1)(?::\d{1,5})?", host):
            return Response(status_code=403)
        if request.headers.get("origin", "http://" + host) != "http://" + host:
            return Response(status_code=403)
    if request.method not in ("GET", "HEAD"):
        if request.headers.get("x-teca") != active():
            return JSONResponse(
                {"detail": "Profilo cambiato. Ricarica la pagina."}, 409
            )
        if int(request.headers.get("content-length", 0)) > 512 * 1024 * 1024:
            return JSONResponse({"detail": "Invia al massimo 512 MB per volta."}, 413)
    return await call_next(request)


@api.exception_handler(ValueError)
async def invalid(_, e):
    return JSONResponse({"detail": str(e)}, 422)


@api.exception_handler(RequestValidationError)
async def invalid_body(_, e):
    return JSONResponse({"detail": "Controlla i valori inseriti."}, 422)


@api.exception_handler(sqlite3.Error)
async def sql_error(_, e):
    return JSONResponse(
        {
            "detail": "Operazione non riuscita. Ricarica i dati e controlla i riferimenti."
        },
        409,
    )


@api.get(P + "/health")
def health():
    return {"app": "Teca", "profile": active(), "mode": MODE}


@api.post(P + "/session")
def login(request: Request, password: str = Form()):
    if request.state.access != "login":
        raise HTTPException(403)
    return network.login(password)


@api.get(P + "/lan")
def lan_status():
    return network.status()


@api.post(P + "/lan")
def lan_change(body: Settings):
    return network.configure(api, body)


@api.get(P + "/lan/qr")
def lan_qr():
    return network.qr()


@api.get(P + "/lan/root.crt")
def lan_cert():
    check(network.ready and (network.home / "root.crt").is_file(), "Attiva prima la LAN.")
    return FileResponse(network.home / "root.crt", media_type="application/x-x509-ca-cert", filename="Teca-LAN.crt")


@api.get(P + "/summary")
def summary(request: Request):
    with db() as c:
        return {
            "access": request.state.access,
            "stats": stats(c),
            "facets": facets(c),
            "conditions": setting(c, "conditions"),
            "hidden": setting(c, "hidden", False),
            "rules": setting(c, "rules", {}),
            "aliases": setting(c, "aliases", {}),
            "last": setting(c, "last", ""),
            "detached": setting(c, "detachedSource", False),
            "profile": active(),
            "mode": MODE,
        }


@api.get(P + "/items")
def items(request: Request):
    with db() as c:
        q = dict(request.query_params)
        return find(c, q, bool(q.get("ids")))


@api.get(P + "/items/{i}")
def item(i: int):
    with db() as c:
        obj = detail(c, i)
        obj["matches"] = suggestions(c, obj)
        return obj


@api.post(P + "/items/{i}/prices")
def item_prices(i: int, body: market.Search):
    with db() as c:
        number = market.validate_item(current(c, i), body)
    return market.lookup(body, number)


@api.get(P + "/events/{i}")
def event_detail(i: int):
    with db() as c:
        return json.loads(
            one(c, "select payload from events where id=?", (i,))["payload"]
        )


@api.get(P + "/analytics")
def analytics_data():
    with db() as c:
        return analytics(c)


@api.post(P + "/series/lookup")
def series_lookup(body: sources.Lookup):
    return sources.lookup(body)


@api.get(P + "/series/history")
def series_history():
    with db() as c:
        return {"last": series_edit.history(c)}


@api.post(P + "/series/preview")
def series_preview(body: series_edit.Plan):
    with db() as c:
        return series_edit.preview(c, body)


@api.post(P + "/series/apply")
def series_apply(body: series_edit.Approval, request: Request):
    with LOCK:
        writable()
        check(
            request.headers.get("x-teca") == active(),
            "Profilo cambiato. Ricarica la pagina.",
        )
        with db(write=True) as c:
            return series_edit.apply(c, body)


@api.post(P + "/series/undo")
def series_undo(body: series_edit.UndoSeries, request: Request):
    with LOCK:
        writable()
        check(
            request.headers.get("x-teca") == active(),
            "Profilo cambiato. Ricarica la pagina.",
        )
        with db(write=True) as c:
            return series_edit.undo_series(c, body.key)


@api.get(P + "/series")
def series():
    with db() as c:
        return collections(c)


@api.get(P + "/references")
def references():
    with db() as c:
        return rows(
            c,
            """select a.id,a.title,a.series,a.number,a.kind,min(p.id) item from cards a left join copies p on p.card=a.id and p.state in ('pending','confirmed') where a.reference or p.id is not null group by a.id order by a.series,a.sortkey""",
        )


@api.get(P + "/media/{i}/{size}")
def image(i: int, size: str):
    root = base()
    with db(root) as c:
        x = one(
            c,
            "select b.hash,o.name,b.format,b.status from photos f join occurrences o on f.occurrence=o.id join blobs b using(hash) where f.id=?",
            (i,),
        )
    if not x or size not in ("file", "full", "small", "large"):
        raise HTTPException(404)
    h = x["hash"]
    path = original(root, h)
    if not path.is_file():
        raise HTTPException(404)
    if size == "file":
        return FileResponse(
            path, filename=x["name"], media_type="application/octet-stream"
        )
    if (
        size == "full"
        and x["format"] in ("JPEG", "PNG", "WEBP", "GIF", "BMP", "AVIF")
        and x["status"] == "ok"
    ):
        return FileResponse(path, media_type="image/" + x["format"].lower())
    if size == "full" and x["status"] == "ok":
        return FileResponse(full_image(root, h), media_type="image/jpeg")
    path = cache(root, h, "large" if size == "full" else size)
    if not path.exists():
        preview(root, h)
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg")


@api.get(P + "/analysis")
def analysis(offset: int = 0):
    return preview_page(base(), max(0, offset))


@api.get(P + "/batches")
def batches():
    with db() as c:
        return [
            json.loads(x[0])
            for x in c.execute("select summary from batches order by created desc")
        ]


@api.get(P + "/storage")
def storage():
    root = base()
    with db(root) as c:
        managed = (
            c.execute("select coalesce(sum(bytes),0) from blobs").fetchone()[0]
            + (root / "catalog.sqlite").stat().st_size
        )
    return {
        "profiles": [
            p.name
            for p in HOME.iterdir()
            if (p.name == MODE or re.fullmatch("restored-[a-f0-9]{10}", p.name))
            and (p / "catalog.sqlite").is_file()
        ],
        "path": os.getenv("HOST_DATA", str(HOME)) + "/" + active(),
        "source": os.getenv("HOST_SOURCE", "/source"),
        "dest": os.getenv("HOST_BACK", str(BACK)),
        "free": shutil.disk_usage(root).free,
        "freeBack": shutil.disk_usage(BACK).free,
        "used": managed,
        "archives": sorted(
            [p.name for p in BACK.glob("Teca_backup_*.zip")], reverse=True
        ),
        "verified": read(root / "verified.json"),
    }


@api.get(P + "/occupancy")
def occupancy():
    root = base()
    total = 0
    for folder, _, files in os.walk(root, followlinks=False):
        for name in files:
            try:
                total += (Path(folder) / name).stat().st_size
            except FileNotFoundError:
                pass
    return {"size": total}


def writable():
    check(
        job.get("status") != "running", "Attendi il completamento del lavoro in corso"
    )


@api.post(P + "/upload/{i}")
def upload(i: int, files: list[UploadFile]):
    with LOCK:
        writable()
        root = base()
        with db(root) as c:
            check(
                current(c, i)["state"] in ("pending", "confirmed"),
                "Elemento non attivo",
            )
        groupid = uid()
        batch = []
        for f in files:
            meta = stage(root, f.file)
            check(
                meta[2]["status"] == "ok",
                "Immagine manuale illeggibile. Usa Importa per conservare file non decodificabili.",
            )
            batch.append((Path(f.filename or "immagine").name, meta))
        with db(root, True) as c:
            for name, meta in batch:
                role = parse(name)["role"]
                register(c, "manual-" + uid(), name, groupid, {"role": role}, meta, i)
        return {"count": len(batch)}


class Command(BaseModel):
    model_config = ConfigDict(extra="allow")
    action: str
    ids: list[int] = []
    data: dict = {}
    values: dict = {}


@api.post(P + "/action")
def action(input: Command, request: Request):
    global job
    d = input.model_dump()
    a = input.action
    if request.state.access != "local" and a in ("switch", "undoBatch", "settings"):
        raise HTTPException(403)
    with LOCK:
        writable()
        if a == "switch":
            check(d.get("profile") in storage()["profiles"], "Archivio non trovato")
            put(HOME / "active.json", d["profile"])
            with network.lock:
                network.sessions.clear()
            loadjob()
            return health()
        with db(write=True) as c:
            if a == "save":
                return save_item(c, d)
            if a in ("group", "copies"):
                return group(c, d)
            if a == "undo":
                return undo(c, d)
            if a == "gallery":
                return gallery(c, d)
            if a == "undoBatch":
                return undo_batch(c, d["batch"])
            if a in ("aliasPreview", "aliasApply", "rulesPreview", "rulesApply"):
                return propose(c, d)
            if a == "link":
                dest = d.get("target") or card(
                    c, {"kind": "book", "title": d.get("title", "")}, ref=True
                )
                relate(c, d["card"], dest, d.get("reason", "Pubblicazione"))
                return {"card": dest}
            if a == "unlink":
                c.execute(
                    "delete from relations where (src=? and dst=?) or (src=? and dst=?)",
                    (d["card"], d["target"], d["target"], d["card"]),
                )
                return {}
            if a == "settings":
                for k, v in d["values"].items():
                    check(
                        k
                        in ("last", "conditions", "rules", "hidden", "detachedSource"),
                        "Preferenza non disponibile",
                    )
                    save(c, k, v)
                return {}
            return bulk(c, d)


class Paused(Exception):
    pass


def run(root, args):
    op = args["action"]

    def step(i, n, partial=None):
        job.update(done=i, total=n)
        if partial:
            job["result"] = partial.copy()
        if i % 50 == 0:
            persist(root)
        if stop.is_set():
            raise Paused()

    try:
        if op == "analyze":
            result = inspect(root, step)
        elif op == "import":
            result = import_all(root, step, args["batch"], args.get("retry", False))
        elif op == "backup":
            result = backup(root, step)
        elif op in ("verify", "restore"):
            result = validate(root, package(args.get("file")), step, op == "restore")
            put(root / "verified.json", result)
        elif op == "export":
            result = export(
                root,
                step,
                args.get("filters"),
                args.get("images", False),
                args.get("fmt", "both"),
            )
        elif op in ("check", "regen"):
            result = audit(root, step, op == "regen")
        else:
            raise ValueError("Operazione non disponibile")
        job.update(result=result, status="done")
    except Paused:
        job.update(status="paused")
    except Exception as e:
        msg = (
            str(e)
            if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError)
            else "Archivio non valido o errore di accesso. Controlla file e spazio libero."
        )
        job.update(status="error", error=msg)
        logger().error("%s %s", op, type(e).__name__)
    finally:
        job["end"] = now()
        persist(root)
        logger().info("%s %s %s", now(), op, job["status"])


@api.post(P + "/jobs")
def start(input: Command):
    global job
    with LOCK:
        if input.action == "pause":
            stop.set()
            return job
        writable()
        args = input.model_dump()
        if input.action == "resume":
            check(
                job.get("status") in ("error", "paused"),
                "Nessuna operazione da riprendere",
            )
            args = job["args"]
        if args["action"] == "import":
            args.setdefault("batch", uid())
        stop.clear()
        job = {
            "args": args,
            "action": args["action"],
            "status": "running",
            "done": 0,
            "total": 0,
            "start": now(),
        }
        persist(base())
        threading.Thread(target=run, args=(base(), args), daemon=True).start()
        return job


@api.get(P + "/jobs")
def progress():
    return job


@api.get("/mark.svg")
def icon():
    return FileResponse("static/mark.svg")


if Path("static/assets").exists():
    api.mount("/assets", StaticFiles(directory="static/assets"))


@api.get("/{path:path}")
def spa(path: str):
    if path.startswith(("api/", "media/", "assets/")) or "." in path:
        raise HTTPException(404)
    return FileResponse("static/index.html")
