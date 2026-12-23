"""Phase 6, Stage 5: Integrated Desktop Application Validation Tests.

Exercises the real composition root (`compose_desktop_boundary`), real
`LivePaperApplication`, real `SqliteOptionsPaperRepository`, real
`OperationalFeedHealthMonitor`, and real `NiftyDesktopApp` window lifecycle
using isolated temporary directories.

Offline only: no Kite connection, no PostgreSQL connection, no broker orders.
"""

from __future__ import annotations

import gc
import json
import shutil
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from src.compliance.audit_trail import AuditTrailStore, default_audit_db_path
from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.composition import compose_desktop_boundary
from src.desktop_app.models import NAV_SECTIONS, DeskCommand
from src.desk_ops.owner_inputs import load_active_risk_profile
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from tests import isolation


def setUpModule() -> None:
    isolation.install()


class Stage5IntegratedValidationTests(unittest.TestCase):
    def test_real_composition_risk_validation_and_confirm_risk(self) -> None:
        real_audit = isolation.REPO_ROOT / "data" / "compliance_audit.sqlite"
        real_before = real_audit.stat() if real_audit.exists() else None
        comp, root = isolation.isolated_desktop_composition(self)
        self.assertTrue(comp.paper_attached)
        self.assertIsNone(comp.composition_error)
        test_audit = default_audit_db_path(comp.journal_path)
        self.assertEqual(test_audit.parent, root / "data")
        isolation.assert_outside_protected(self, test_audit)

        cfg = comp.boundary.read_risk_config()
        self.assertTrue(cfg.loaded)
        self.assertTrue(cfg.owner_approved)
        self.assertTrue(bool(cfg.raw_payload))

        # Invalid draft must be rejected (P1-1 fix verification)
        bad_res = comp.boundary.send_command(
            DeskCommand(action="validate_risk_draft", payload={"risk_settings": {}})
        )
        self.assertFalse(bad_res.accepted)
        self.assertEqual(bad_res.status, "INVALID_RISK_CONFIG")

        # Valid full payload passes without mutating disk
        ok_res = comp.boundary.send_command(
            DeskCommand(action="validate_risk_draft", payload=cfg.raw_payload)
        )
        self.assertTrue(ok_res.accepted)
        self.assertEqual(ok_res.status, "VALIDATED_NOT_SAVED")

        # Confirm risk profile through boundary on real LivePaperApplication (P1-2 fix verification)
        conf_res = comp.boundary.send_command(DeskCommand(action="paper_confirm_risk"))
        self.assertTrue(conf_res.accepted, conf_res.message)
        ws = comp.boundary.read_paper_workspace()
        self.assertTrue(ws.risk_confirmed)

        # Start without confirm_live_market_data_paper=True is refused safely
        start_res = comp.boundary.send_command(DeskCommand(action="paper_start"))
        self.assertFalse(start_res.accepted)
        self.assertEqual(start_res.status, "REFUSED")

        # The confirmation was audited, in the test-owned audit database only.
        events = AuditTrailStore(test_audit).list_events(event_type="OPERATOR_APPROVAL")
        self.assertEqual(len(events), 1)
        expected = load_active_risk_profile(root / "config" / "operator" / "desk_config.json")
        self.assertEqual(events[0].payload["action"], "confirm_risk_profile")
        self.assertEqual(events[0].payload["fingerprint"], expected["fingerprint"])
        self.assertTrue(AuditTrailStore(test_audit).verify_integrity().valid)
        real_after = real_audit.stat() if real_audit.exists() else None
        if real_before is not None:
            self.assertEqual((real_after.st_size, real_after.st_mtime_ns),
                             (real_before.st_size, real_before.st_mtime_ns))
        isolation.assert_no_violations(self)

    def test_ui_reopen_does_not_duplicate_engine_and_preserves_gates(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config" / "operator").mkdir(parents=True, exist_ok=True)
            (root / "logs").mkdir(parents=True, exist_ok=True)
            (root / "data").mkdir(parents=True, exist_ok=True)

            shutil.copy2(
                repo_root / "config" / "operator" / "desk_config.json",
                root / "config" / "operator" / "desk_config.json",
            )
            paths_file = root / "config" / "operator" / "launch_paths.json"
            paths_file.write_text(
                json.dumps(
                    {
                        "desk_config": "config/operator/desk_config.json",
                        "paper_journal": "data/paper_session.sqlite",
                        "collector_status_log": "logs/nifty_collector_status.jsonl",
                    }
                ),
                encoding="utf-8",
            )
            lock_path = root / "logs" / "nifty_collector_supervisor.lock"
            lock_path.write_text(json.dumps({"pid": 99999}), encoding="utf-8")

            comp = compose_desktop_boundary(
                project_root=root,
                paths_file=paths_file,
                allow_in_process_fallback=True,
            )
            self.assertTrue(comp.paper_attached)

            # Open UI #1, navigate all screens, close UI #1
            tk1 = tk.Tk()
            tk1.withdraw()
            app1 = NiftyDesktopApp(
                boundary=comp.boundary,
                preferences_path=root / "ui_prefs.json",
                root=tk1,
            )
            try:
                for section in NAV_SECTIONS:
                    app1.select_section(section)
                tk1.update_idletasks()
            finally:
                app1.close()
                tk1.destroy()
                del app1, tk1
                gc.collect()

            self.assertTrue(lock_path.exists())

            # Reopen UI #2 against same composed boundary without duplicate session
            tk2 = tk.Tk()
            tk2.withdraw()
            app2 = NiftyDesktopApp(
                boundary=comp.boundary,
                preferences_path=root / "ui_prefs.json",
                root=tk2,
            )
            try:
                self.assertEqual(app2.active_section, NAV_SECTIONS[-1])
                tk2.update_idletasks()
            finally:
                app2.close()
                tk2.destroy()
                del app2, tk2
                gc.collect()

            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
