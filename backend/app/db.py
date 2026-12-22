from pathlib import Path
import json, os, uuid, sqlite3, threading, logging, logging.handlers
from contextlib import contextmanager
from datetime import datetime, timezone
from sqlalchemy import create_engine, event
from sqlalchemy.pool import NullPool
from alembic import command
from alembic.config import Config

HOME = Path(os.environ.get("TECA_HOME", "/data"))
BACK = Path(os.environ.get("TECA_BACK", "/backups"))
SOURCE = Path(os.environ.get("TECA_SOURCE", "/source"))
MODE = os.getenv("TECA_MODE", "personal")
if MODE != "personal" and not str(HOME).startswith("/tmp/teca-"):
    raise RuntimeError("Profilo di prova non isolato")
LOCK = threading.RLock()
SCHEMA = "0001"
VERSION = "1.0.0"


def uid():
    return uuid.uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def put(path, obj):
    tmp = path.with_suffix(".part")
    tmp.write_text(js(obj), encoding="utf-8")
    tmp.replace(path)


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def active():
    return read(HOME / "active.json", MODE)


def base():
    return HOME / active()


def engine(path):
    eng = create_engine(
        "sqlite:///" + str(path / "catalog.sqlite"),
        poolclass=NullPool,
        connect_args={"timeout": 15},
    )

    @event.listens_for(eng, "connect")
    def setup(c, _):
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA trusted_schema=OFF")
        c.execute("PRAGMA busy_timeout=15000")

    return eng


@contextmanager
def db(path=None, write=False):
    eng = engine(path or base())
    cx = eng.raw_connection()
    try:
        c = cx.driver_connection
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        c.commit()
    except Exception:
        cx.rollback()
        raise
    finally:
        cx.close()
        eng.dispose()


def rows(c, q, p=()):
    return [dict(r) for r in c.execute(q, p)]


def one(c, q, p=()):
    r = c.execute(q, p).fetchone()
    return dict(r) if r else None


def val(c, q, p=()):
    return c.execute(q, p).fetchone()[0]


def setting(c, k, default=None):
    row = one(c, "select value from settings where key=?", (k,))
    return json.loads(row["value"]) if row else default


def save(c, k, v):
    c.execute("insert or replace into settings values(?,?)", (k, js(v)))


def init(path=None):
    path = path or base()
    for d in (path, path / "originals", path / "cache", path / "tmp", BACK):
        d.mkdir(parents=True, exist_ok=True)
    file = path / "catalog.sqlite"
    if file.exists() and file.stat().st_size:
        with db(path) as c:
            if val(c, "select version_num from alembic_version") != SCHEMA:
                raise ValueError(
                    "Versione archivio diversa. Creare un backup verificato con la versione precedente prima della migrazione."
                )
        return
    cfg = Config()
    cfg.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "migrations")
    )
    cfg.attributes["engine"] = engine(path)
    command.upgrade(cfg, "head")
    with db(path, True) as c:
        save(c, "uuid", uid())
        save(
            c,
            "conditions",
            {
                "book": [
                    "Da valutare",
                    "Scarso",
                    "Discreto",
                    "Buono",
                    "Ottimo",
                    "Edicola",
                ],
                "art": ["Da valutare", "Discreto", "Buono", "Ottimo"],
                "coin": ["Da valutare", "Buono", "Ottimo"],
                "unknown": ["Da valutare"],
            },
        )


def logger():
    log = logging.getLogger("teca")
    if not log.handlers:
        log.setLevel(logging.INFO)
        log.addHandler(
            logging.handlers.RotatingFileHandler(
                HOME / "teca.log", maxBytes=200000, backupCount=3
            )
        )
    return log
