"""M11F-I: monitoring, risk, emergency-stop, recovery and UI integration."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.desktop_app.models import DashboardSnapshot  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.m11.emergency import (  # noqa: E402
    EmergencyStopStoreError,
    PersistentEmergencyStop,
    observe_existing_emergency_stop_active,
)
from src.execution.m11.monitoring import build_monitoring_snapshot  # noqa: E402
from src.execution.m11.readiness import build_m11_execution_view  # noqa: E402
from src.execution.m11.recovery import evaluate_recovery  # noqa: E402
from src.execution.m11.risk_gate import evaluate_m11_risk_gate  # noqa: E402
from src.qorvex_ui.screens import _m11_dashboard_rows, _m11_execution_rows, _m11_positions_rows  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)
REPO = Path(__file__).resolve().parents[1]


def _passing_flags() -> dict[str, bool]:
    return {
        "risk_profile_confirmed": True,
        "account_fresh": True,
        "market_data_fresh": True,
        "static_ip_verified": True,
        "execution_auth_valid": True,
        "compliance_complete": True,
        "broker_rms_verified": True,
        "order_type_supported": True,
        "exposure_within_limits": True,
        "daily_loss_ceiling_clear": True,
        "trade_count_within_limit": True,
        "reconciliation_resolved": True,
        "emergency_stop_clear": True,
        "account_source": "KITE_READ_ONLY",
    }


class MonitoringRiskEmergencyUiTests(unittest.TestCase):
    def test_monitoring_does_not_fabricate_genuine_values(self) -> None:
        missing = build_monitoring_snapshot(now=T0, account={})
        self.assertEqual(missing["available_funds"], "UNAVAILABLE")
        self.assertFalse(missing["fabricated_live_values"])
        genuine = build_monitoring_snapshot(
            now=T0,
            account={
                "genuine": True,
                "connection_state": "CONNECTED",
                "freshness": "FRESH",
                "available_funds": "10000",
                "available_margin": "10000",
            },
            orders=[{"status": "OPEN"}],
            positions=[{"tradingsymbol": "NIFTY"}],
        )
        self.assertTrue(genuine["genuine"])
        self.assertEqual(genuine["available_funds"], "10000")
        synthetic = build_monitoring_snapshot(now=T0, account={"available_funds": "1"}, synthetic=True)
        self.assertTrue(synthetic["synthetic"])
        self.assertFalse(synthetic["genuine"])

    def test_risk_gate_rejects_missing_evidence_ai_override_and_disabled_execution(self) -> None:
        refused = evaluate_m11_risk_gate(now=T0, flags={}, provenance="SYNTHETIC")
        self.assertFalse(refused.allowed)
        self.assertTrue(any(item.startswith("rejected:") for item in refused.reasons))
        ai = evaluate_m11_risk_gate(now=T0, flags=_passing_flags(), provenance="SYNTHETIC", ai_override_requested=True)
        self.assertFalse(ai.allowed)
        self.assertIn("ai_cannot_bypass_deterministic_risk", ai.reasons)
        passing = evaluate_m11_risk_gate(now=T0, flags=_passing_flags(), provenance="SYNTHETIC")
        self.assertFalse(passing.allowed)
        self.assertIn("order_execution_disabled", passing.reasons)
        unconfirmed = evaluate_m11_risk_gate(
            now=T0,
            flags={**_passing_flags(), "risk_profile_confirmed": False},
            provenance="SYNTHETIC",
        )
        self.assertIn("rejected:risk_profile_confirmed", unconfirmed.reasons)

    def test_emergency_stop_persists_blocks_admission_and_requires_owner_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PersistentEmergencyStop(Path(tmp) / "estop.json")
            self.assertFalse(store.snapshot()["stopped"])
            store.activate(reason="operator_stop", correlation_id="c1", now=T0)
            reloaded = PersistentEmergencyStop(Path(tmp) / "estop.json")
            snap = reloaded.snapshot()
            self.assertTrue(snap["stopped"])
            self.assertTrue(snap["admission_blocked"])
            report = reloaded.evaluate(
                now=T0,
                outstanding_orders=[{"client_order_id": "o1", "broker_order_id": "B1"}],
            )
            self.assertTrue(report["local_preparation_is_not_broker_cancel"])
            self.assertFalse(report["live_cancel_transmitted"])
            self.assertFalse(report["broker_cancellation_verified"])
            with self.assertRaises(EmergencyStopStoreError):
                reloaded.reset(reason="resume", correlation_id="c2", owner_authorized=False, now=T0)
            reset = reloaded.reset(reason="owner_reset", correlation_id="c3", owner_authorized=True, now=T0)
            self.assertFalse(reset["stopped"])

    def test_corrupt_emergency_store_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "estop.json"
            path.write_text("{not-json", encoding="utf-8")
            snap = PersistentEmergencyStop(path).snapshot()
            self.assertTrue(snap["corrupt_fail_closed"])
            self.assertTrue(snap["admission_blocked"])

    def test_recovery_requires_clean_reconciliation_and_validated_state(self) -> None:
        blocked = evaluate_recovery(
            now=T0,
            scenario="unknown_order_outcome",
            reconciliation_outcome="RECONCILIATION_REQUIRED",
            emergency_stop_active=False,
            state_validated=True,
        )
        self.assertFalse(blocked["resume_allowed"])
        estop = evaluate_recovery(
            now=T0,
            scenario="emergency_stop_activation",
            reconciliation_outcome="CLEAN",
            emergency_stop_active=True,
            state_validated=True,
            owner_authorized_reset=False,
        )
        self.assertFalse(estop["resume_allowed"])
        ready = evaluate_recovery(
            now=T0,
            scenario="internet_disconnection",
            reconciliation_outcome="CLEAN",
            emergency_stop_active=False,
            state_validated=True,
        )
        self.assertTrue(ready["resume_allowed"])
        self.assertFalse(ready["execution_enabled_by_recovery"])

    def test_readiness_view_and_ui_rows_fail_closed(self) -> None:
        view = build_m11_execution_view(now=T0, readiness={"overall": "NOT_READY", "ui_status": {}}, account={})
        self.assertTrue(view["execution_disabled"])
        self.assertFalse(view["execution_ready"])
        self.assertFalse(view["authentication_enables_execution"])
        self.assertFalse(view["mutation_network_transmitted"])
        self.assertEqual(view["static_ip"]["state"], "NOT_CONFIGURED")
        self.assertFalse(view["options_boundary"]["option_chains_exposed"])
        missing = _m11_execution_rows(type("S", (), {"m11_execution": None})())
        labels = dict((label, text) for label, text, _k in missing)
        self.assertEqual(labels["M11 Execution"], "DISABLED")
        rows = dict((label, text) for label, text, _k in _m11_execution_rows(type("S", (), {"m11_execution": view})()))
        self.assertEqual(rows["M11 Execution"], "DISABLED")
        self.assertEqual(rows["M11 Network Mutation"], "NONE TRANSMITTED")
        dash_rows = dict((label, text) for label, text, _k in _m11_dashboard_rows(type("S", (), {"m11_execution": view})()))
        self.assertEqual(dash_rows["M11 Exec Ready"], "NOT_READY")
        pos_rows = dict((label, text) for label, text, _k in _m11_positions_rows(type("S", (), {"m11_execution": view})()))
        self.assertEqual(pos_rows["M11 Execution"], "DISABLED")
        self.assertEqual(pos_rows["M11 Open Orders"], "UNAVAILABLE")
        self.assertIn("m11_execution", DashboardSnapshot.__dataclass_fields__)
        self.assertFalse(view["risk_gate"]["allowed"])
        self.assertIn("order_execution_disabled", view["risk_gate"]["reasons"])
        self.assertEqual(view["auth"]["credentials"]["api_key_present"], False)

    def test_genuine_books_and_pnl_aliases_propagate_without_fabricating_missing_lists(self) -> None:
        missing_books = build_monitoring_snapshot(
            now=T0,
            account={
                "genuine": True,
                "connection_state": "CONNECTED",
                "freshness": "FRESH",
                "available_funds": "10000",
                "realised_pnl": "0",
                "unrealised_pnl": "0",
            },
        )
        self.assertEqual(missing_books["open_orders"], "UNAVAILABLE")
        self.assertEqual(missing_books["positions"], "UNAVAILABLE")
        self.assertEqual(missing_books["realized_pnl"], "0")
        genuine = build_m11_execution_view(
            now=T0,
            readiness={"overall": "NOT_READY", "ui_status": {}},
            account={
                "genuine": True,
                "connection_state": "CONNECTED",
                "freshness": "FRESH",
                "available_funds": "10000",
                "available_margin": "10000",
                "realised_pnl": "12.5",
                "open_orders": [{"status": "OPEN"}],
                "positions": [{"tradingsymbol": "NIFTY", "quantity": 0}],
                "reconciliation": {"status": "CLEAN"},
            },
        )
        self.assertEqual(genuine["monitoring"]["open_orders"], 1)
        self.assertEqual(genuine["monitoring"]["positions"], 1)
        self.assertEqual(genuine["monitoring"]["realized_pnl"], "12.5")
        self.assertEqual(genuine["monitoring"]["completed_orders"], "UNAVAILABLE")
        self.assertEqual(genuine["monitoring"]["rejected_orders"], "UNAVAILABLE")
        self.assertEqual(genuine["reconciliation"]["outcome"], "UNVERIFIED")
        self.assertIn("trade_book_unavailable", genuine["reconciliation"]["discrepancies"])
        pos_rows = dict((label, text) for label, text, _k in _m11_positions_rows(type("S", (), {"m11_execution": genuine})()))
        self.assertEqual(pos_rows["M11 Open Orders"], "1")
        with_trades = build_m11_execution_view(
            now=T0,
            account={
                "genuine": True,
                "freshness": "FRESH",
                "available_margin": "10000",
                "orders": [],
                "open_orders": [],
                "positions": [],
                "trades": [],
            },
        )
        self.assertEqual(with_trades["monitoring"]["completed_orders"], 0)
        self.assertEqual(with_trades["reconciliation"]["audit"]["trade_count"], 0)
        zero_view = build_m11_execution_view(
            now=T0,
            account={
                "genuine": True,
                "freshness": "FRESH",
                "open_orders": [],
                "positions": [],
            },
        )
        zero_rows = dict((label, text) for label, text, _k in _m11_positions_rows(type("S", (), {"m11_execution": zero_view})()))
        self.assertEqual(zero_rows["M11 Open Orders"], "0")
        self.assertEqual(zero_rows["M11 Positions"], "0")
        self.assertEqual(zero_view["reconciliation"]["outcome"], "UNVERIFIED")

    def test_missing_emergency_store_stays_unverified_and_corrupt_store_fails_closed(self) -> None:
        self.assertIsNone(observe_existing_emergency_stop_active())
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.sqlite"
            self.assertIsNone(observe_existing_emergency_stop_active(missing))
            corrupt = Path(tmp) / "corrupt.sqlite"
            corrupt.write_text("not-a-database", encoding="utf-8")
            self.assertTrue(observe_existing_emergency_stop_active(corrupt))
        view = build_m11_execution_view(now=T0, account={})
        self.assertEqual(view["states"]["emergency_stop"], "UNVERIFIED")

    def test_on_disk_runtime_wiring_and_safety(self) -> None:
        observation = (REPO / "src/desk_ops/engine_observation.py").read_text(encoding="utf-8")
        server = (REPO / "src/desk_ops/live_paper_app_server.py").read_text(encoding="utf-8")
        remote = (REPO / "src/desktop_app/remote_boundary.py").read_text(encoding="utf-8")
        screens = (REPO / "src/qorvex_ui/screens.py").read_text(encoding="utf-8")
        self.assertIn("m11_execution", observation)
        self.assertIn("m11_execution", server)
        self.assertIn("m11_execution", remote)
        self.assertIn("_m11_execution_rows", screens)
        engine_cli = (REPO / "src/desk_ops/paper_engine_service.py").read_text(encoding="utf-8")
        self.assertIn("--lock-path", engine_cli)
        self.assertIn("--endpoint-path", engine_cli)
        self.assertNotIn("Enable Live Orders", screens)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(broker_cancel_all_enabled(), False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)
