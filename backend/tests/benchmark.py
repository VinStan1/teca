"""10.000 schede sintetiche con riuso degli stessi quattro originali."""

import time
from app.db import db, MODE, base, init, now, val, put
from app.catalog import copy, card
from app.imports import analyze, import_all
from app.query import find
from .fixtures_source import create

assert MODE == "test"
init()
create()
put(base() / "analysis.json", analyze())
import_all(base(), lambda *args: None)
start = time.monotonic()
with db(write=True) as c:
    n = val(c, "select count(*) from copies")
    for i in range(n, 10000):
        series = "Raccolta " + str(i // 100)
        t = (
            "Un racconto straordinariamente lungo fra le foreste e le città silenziose della montagna"
            if i % 7 == 0
            else ""
        )
        a = card(
            c, {"kind": "book", "series": series, "number": str(i % 100), "title": t}
        )
        b = copy(c, a, {}, state="pending")
        if i % 9:
            o = c.execute(
                "insert into occurrences(source,path,pathkey,name,hash,batch,created,proposal) select 'demo',?,?,name,hash,'benchmark',?,'{}' from occurrences where id=?",
                (str(i), str(i), now(), 1 + i % 5),
            ).lastrowid
            c.execute(
                "insert into photos(copy,occurrence,role,position,cover) values(?,?,'fronte',0,1)",
                (b, o),
            )
print("creazione", round(time.monotonic() - start, 3))
with db() as c:
    for label, q, ids in [
        ("pagina", {}, False),
        ("ricerca", {"q": "raccolta 12"}, False),
        ("profonda", {"start": 9000}, False),
        ("selezione", {}, True),
    ]:
        start = time.monotonic()
        result = find(c, q, ids)
        print(
            label,
            len(result) if ids else result["total"],
            round((time.monotonic() - start) * 1000, 1),
            "ms",
        )
