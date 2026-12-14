"""Create one new synthetic SQLite fixture; never use an existing path."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

if len(sys.argv) != 2:
    raise SystemExit("Usage: python make_demo.py NEW_PATH.sqlite3")
dest = Path(sys.argv[1])
with dest.open("xb"):
    pass
with closing(sqlite3.connect(dest)) as db, db:
    db.executescript("""
        CREATE TABLE status (id INTEGER PRIMARY KEY, note TEXT NOT NULL);
        INSERT INTO status(note) VALUES ('synthetic test record only');
        CREATE INDEX status_note ON status(note);
        CREATE VIEW status_view AS SELECT id FROM status;
    """)
print("Synthetic SQLite database created.")
