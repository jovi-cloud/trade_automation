"""Self-tests for the protected-path guard in tests/isolation.py.

Probes target non-existent sub-directories inside protected folders, so even a
broken guard could not create or modify anything real.
"""

from __future__ import annotations

import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tests import isolation

PROBE_DIR = isolation.REPO_ROOT / "data" / "__isolation_probe_does_not_exist__"


def setUpModule() -> None:
    isolation.install()


class ProtectedPathGuardTests(unittest.TestCase):
    def tearDown(self) -> None:
        isolation.reset_violations()

    def test_real_operator_paths_are_protected(self) -> None:
        root = isolation.REPO_ROOT
        for rel in ("data/compliance_audit.sqlite", "data/paper_session.sqlite", "config/operator/desk_config.json",
                    "logs/nifty_paper_engine.lock", "research/candidate_datasets/x.csv",
                    "data/historical_intelligence/historical_lab.sqlite"):
            self.assertTrue(isolation.is_protected(root / rel), rel)
        self.assertTrue(isolation.is_protected((root / "data" / "compliance_audit.sqlite").as_uri() + "?mode=ro"))
        self.assertTrue(isolation.is_protected(f"file:{root / 'data' / 'paper_session.sqlite'}?mode=ro"))
        for rel in ("tests/fixtures/historical_5m_ist.csv", "src/compliance/audit_trail.py"):
            self.assertFalse(isolation.is_protected(root / rel), rel)
        self.assertFalse(isolation.is_protected(":memory:"))
        self.assertFalse(isolation.is_protected(Path(tempfile.gettempdir()) / "x.sqlite"))

    def test_sqlite_connect_fails_closed_and_is_recorded(self) -> None:
        self.assertTrue(isolation.installed())
        with self.assertRaises(isolation.ProtectedPathError):
            sqlite3.connect(PROBE_DIR / "probe.sqlite")
        with self.assertRaises(isolation.ProtectedPathError):
            sqlite3.connect(f"file:{PROBE_DIR / 'probe.sqlite'}?mode=ro", uri=True)
        self.assertEqual(len(isolation.violations()), 2)
        self.assertFalse(PROBE_DIR.exists())

    def test_file_writes_renames_and_deletes_fail_closed(self) -> None:
        target = PROBE_DIR / "probe.txt"
        for attempt in (lambda: open(target, "w"), lambda: target.write_text("x"), lambda: open(target, "a"),
                        lambda: os.replace(Path(tempfile.gettempdir()) / "nope", target),
                        lambda: os.remove(target), lambda: target.unlink(),
                        lambda: PROBE_DIR.mkdir(parents=True, exist_ok=True)):
            with self.assertRaises(isolation.ProtectedPathError):
                attempt()
        self.assertFalse(PROBE_DIR.exists())

    def test_audit_store_cannot_target_real_database(self) -> None:
        from src.compliance.audit_trail import AuditTrailStore

        with self.assertRaises(isolation.ProtectedPathError):
            AuditTrailStore(PROBE_DIR / "compliance_audit.sqlite")
        self.assertFalse(PROBE_DIR.exists())

    def test_reads_and_temporary_databases_still_work(self) -> None:
        text = (isolation.REPO_ROOT / "config" / "operator" / "desk_config.json").read_text(encoding="utf-8")
        self.assertTrue(text)
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(Path(tmp) / "ok.sqlite")
            con.execute("CREATE TABLE t (x)")
            con.close()
            (Path(tmp) / "ok.txt").write_text("ok", encoding="utf-8")
        self.assertEqual(isolation.violations(), ())

    def test_postgres_connections_blocked(self) -> None:
        for name in ("psycopg", "psycopg2"):
            try:
                module = __import__(name)
            except ImportError:
                continue
            with self.assertRaises(isolation.ProtectedPathError):
                getattr(module, "con" + "nect")("host=invalid.invalid")

    def test_isolated_desktop_composition_uses_temporary_paths(self) -> None:
        from src.compliance.audit_trail import default_audit_db_path

        comp, root = isolation.isolated_desktop_composition(self)
        self.assertTrue(comp.paper_attached)
        self.assertTrue(str(comp.journal_path).startswith(str(root)))
        self.assertFalse(isolation.is_protected(default_audit_db_path(comp.journal_path)))
        self.assertEqual(isolation.violations(), ())


class StaticIsolationTests(unittest.TestCase):
    def test_no_test_composes_desktop_boundary_against_the_real_root(self) -> None:
        offenders = []
        call = re.compile(r"compose_desktop_boundary\(([^()]*(?:\([^()]*\)[^()]*)*)\)", re.S)
        for path in sorted((isolation.REPO_ROOT / "tests").glob("test_*.py")):
            for m in call.finditer(path.read_text(encoding="utf-8", errors="replace")):
                if "project_root" not in m.group(1):
                    line = path.read_text(encoding="utf-8", errors="replace")[: m.start()].count("\n") + 1
                    offenders.append(f"{path.name}:{line}")
        self.assertEqual(offenders, [], "use tests.isolation.isolated_desktop_composition instead")


if __name__ == "__main__":
    unittest.main()
