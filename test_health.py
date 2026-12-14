from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


def run(tool, *args):
    return subprocess.run([sys.executable, str(ROOT / tool), *map(str, args)], capture_output=True,
                          text=True, timeout=5)


class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "demo-test.sqlite3"
        created = run("make_demo.py", self.db)
        self.assertEqual(created.returncode, 0, created.stderr)

    def test_real_check_and_file_is_unchanged(self):
        first = sha256(self.db.read_bytes()).hexdigest()
        page = self.root / "report.html"
        r = run("db_health.py", "--db", self.db, "--html", page)
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)
        self.assertEqual(report["quick_check"], "ok")
        self.assertEqual(report["schema_object_counts"], {"table": 1, "index": 1, "view": 1, "trigger": 0})
        self.assertNotIn(self.db.name, r.stdout + page.read_text())
        self.assertNotIn("synthetic test record", r.stdout + page.read_text())
        self.assertEqual(first, sha256(self.db.read_bytes()).hexdigest())
        self.assertEqual(sorted(x.name for x in self.root.iterdir()), ["demo-test.sqlite3", "report.html"])

    def test_invalid_data_and_missing_file(self):
        raw = self.root / "not-a-db.txt"
        raw.write_text("test")
        self.assertEqual(run("db_health.py", "--db", raw).returncode, 2)
        self.assertEqual(run("db_health.py", "--db", self.root / "missing").returncode, 2)
        self.assertFalse((self.root / "missing").exists())

    def test_nonempty_sidecar_refused(self):
        self.db.with_name(self.db.name + "-wal").write_bytes(b"synthetic sidecar")
        r = run("db_health.py", "--db", self.db)
        self.assertEqual(r.returncode, 2)
        self.assertIn("consistent snapshot", r.stderr)

    def test_malformed_sqlite_file(self):
        # Preserve the signature but truncate the file inside its first page.
        self.db.write_bytes(self.db.read_bytes()[:256])
        r = run("db_health.py", "--db", self.db)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "integrity_issue")
