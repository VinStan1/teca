"""Client locale al servizio. L'analisi non scrive nel catalogo."""

import sys, time, json, urllib.request
from .imports import analyze
from .db import js


def call(path, data=None, profile=None):
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/v1/" + path,
        data=js(data).encode() if data else None,
        headers={"X-Teca": profile or "", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


def public(d):
    return {
        k: v for k, v in d.items() if isinstance(v, (float, int)) or k == "types"
    } | {k: len(v) for k, v in d.items() if k in ("errors", "failed")}


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "analyze":
        print(js(public(analyze())))
    elif action == "status":
        j = call("jobs")
        print(
            js(
                {
                    "profile": call("health")["profile"],
                    "stats": public(call("summary")["stats"]),
                    "job": j.get("status"),
                    "report": public(j.get("result", {})),
                }
            )
        )
    else:
        prof = call("health")["profile"]
        if action == "bootstrap":
            summary = call("summary")["stats"]
            if (
                prof != "personal"
                or any(summary[k] for k in ("occurrences", "total", "trash", "blobs"))
                or call("references")
            ):
                sys.exit("Profilo non vuoto o non personale")
        for task in ["analyze", "import"] if action == "bootstrap" else [action]:
            job = call("jobs", {"action": task}, prof)
            while job["status"] == "running":
                time.sleep(2)
                job = call("jobs")
                if job["done"] % 100 < 10:
                    print(task, job["done"], job["total"])
            print(job["status"], js(public(job.get("result", {}))))
            if job["status"] != "done":
                sys.exit(1)
