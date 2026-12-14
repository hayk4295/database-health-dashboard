"""Inspect an explicit, offline SQLite snapshot and render a local health report."""
import argparse
from contextlib import closing
from html import escape
import json
from pathlib import Path
import sqlite3
import sys
import time

MAX_BYTES = 1024 * 1024 * 1024
MAGIC = b"SQLite format 3\x00"


class InputError(ValueError):
    pass


def inspect(path, timeout):
    path = path.resolve(strict=True)
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise InputError("provide a regular SQLite snapshot no larger than 1 GiB")
    for suffix in ("-wal", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        try:
            if sidecar.stat().st_size:
                raise InputError("nonempty WAL/journal present; export a consistent snapshot first")
        except FileNotFoundError:
            pass
    with path.open("rb") as f:
        if f.read(len(MAGIC)) != MAGIC:
            raise InputError("file does not have a SQLite 3 header")
    deadline = time.monotonic() + timeout
    uri = path.as_uri() + "?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=min(timeout, 1))) as db:
            db.set_progress_handler(lambda: int(deadline <= time.monotonic()), 1000)
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            check = db.execute("PRAGMA quick_check(1)").fetchone()
            if not check or check[0] != "ok":
                return {"status": "integrity_issue", "quick_check": "failed"}
            pages = db.execute("PRAGMA page_count").fetchone()[0]
            size = db.execute("PRAGMA page_size").fetchone()[0]
            free = db.execute("PRAGMA freelist_count").fetchone()[0]
            counts = dict(db.execute(
                "SELECT type,count(*) FROM sqlite_schema WHERE substr(name,1,7)<>'sqlite_' GROUP BY type"
            ))
            return {
                "status": "healthy", "quick_check": "ok",
                "page_count": pages, "page_size_bytes": size, "freelist_pages": free,
                "sqlite_page_bytes": pages * size, "reusable_page_bytes": free * size,
                "schema_object_counts": {kind: counts.get(kind, 0) for kind in ("table", "index", "view", "trigger")},
            }
    except sqlite3.DatabaseError:
        # Do not echo malformed-page or schema diagnostics; they can include names.
        if time.monotonic() >= deadline:
            return {"status": "incomplete", "quick_check": "time_budget_exceeded"}
        return {"status": "integrity_issue", "quick_check": "database_read_error"}


def render(data):
    cells = {
        "Status": data["status"],
        "Quick check": data["quick_check"],
        **({"Pages": data["page_count"], "Page size (bytes)": data["page_size_bytes"],
            "Reusable pages": data["freelist_pages"], "Approximate page bytes": data["sqlite_page_bytes"],
            **{f"{k.title()} count": v for k, v in data["schema_object_counts"].items()}}
           if data["status"] == "healthy" else {}),
    }
    rows = "".join(f'<tr><th scope="row">{escape(k)}</th><td>{escape(str(v))}</td></tr>' for k, v in cells.items())
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>SQLite Database Health</title><style>'
            'body{font:1rem system-ui;max-width:48rem;margin:2rem auto;padding:0 1rem;color:#183348;background:#eff5fa}'
            'table{border-collapse:collapse;width:100%;background:white}th,td{border-bottom:1px solid #c0ccd4;'
            'text-align:left;padding:.65rem}</style></head><body><h1>SQLite Database Health</h1>'
            '<p>Offline integrity and storage snapshot. This is not a live database monitoring panel.</p>'
            f'<table><thead><tr><th scope="col">Metric</th><th scope="col">Value</th></tr></thead><tbody>{rows}'
            '</tbody></table></body></html>\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True, type=Path, help="existing, consistent local SQLite snapshot")
    p.add_argument("--seconds", type=float, default=5, help="SQLite progress budget (0.2–15 seconds)")
    p.add_argument("--html", type=Path, help="new local HTML file; never overwrites")
    a = p.parse_args()
    try:
        if not .2 <= a.seconds <= 15:
            raise InputError("seconds must be 0.2–15")
        result = inspect(a.db, a.seconds)
        if a.html:
            with a.html.open("x", encoding="utf-8") as f:
                f.write(render(result))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Cannot check snapshot: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return {"healthy": 0, "integrity_issue": 1, "incomplete": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
