"""M6R+: desktop Qt platform handling and engine-backed readiness presentation.

Synthetic only. No production services, no .kite access, no live orders.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.desktop_app.models import DashboardSnapshot  # noqa: E402
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary  # noqa: E402
from src.execution.execution_readiness import default_offline_readiness  # noqa: E402
from src.qorvex_ui.__main__ import ensure_desktop_qt_platform  # noqa: E402
from src.qorvex_ui.screens import (  # noqa: E402
    _execution_readiness_compact_rows,
    _execution_readiness_rows,
    _execution_readiness_summary_rows,
)


REPO = Path(__file__).resolve().parents[1]


def _minimal_dashboard(**overrides) -> DashboardSnapshot:
    values = dict(
        refreshed_at=datetime.now(timezone.utc),
        telemetry_status="UNKNOWN",
        nifty_spot="UNAVAILABLE",
        last_tick_at="UNKNOWN",
        tick_age_display="UNKNOWN",
        accepted_ticks=None,
        market_session_status="CLOSED",
        market_data_connection="DISCONNECTED",
        market_data_source="UNAVAILABLE",
        latest_1m_timestamp="UNKNOWN",
        latest_5m_timestamp="UNKNOWN",
        candle_freshness_status="STALE",
        candle_warnings=(),
        candle_source="UNAVAILABLE",
        persistence_enabled=False,
        persistence_health_state="DISABLED",
        persisted_candles=None,
        unpersisted_candles=None,
        last_persistence_error=None,
        reconciliation_health_state="UNKNOWN",
        persistence_source="UNAVAILABLE",
        supervisor_state="UNKNOWN",
        collector_process_state="UNKNOWN",
        recovery_attempt_count=0,
        last_recovery_event="",
        recovery_failed=False,
        supervisor_source="UNAVAILABLE",
        feed_overall_state="UNKNOWN",
        health_reasons=(),
        trading_engine_status="IDLE (REMOTE PID 5248)",
        engine_lifecycle_independent=True,
        engine_status_source="LIVE_ENGINE",
        broker_connection_status="DISABLED",
        broker_status_source="UNAVAILABLE",
        trading_mode="PAPER",
        real_execution_available=False,
        order_mutation_enabled=False,
        open_positions=(),
        positions_source="UNAVAILABLE",
        todays_trade_count=None,
        todays_pnl="NOT AVAILABLE",
        pnl_source="UNAVAILABLE",
        recent_events=(),
        events_source="UNAVAILABLE",
    )
    values.update(overrides)
    return DashboardSnapshot(**values)


class DesktopQtPlatformTests(unittest.TestCase):
    def test_desktop_launch_clears_leaked_offscreen_platform(self) -> None:
        with patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}, clear=False):
            os.environ.pop("QORVEX_ISOLATED_TEST_RUN", None)
            cleared = ensure_desktop_qt_platform()
            self.assertEqual(cleared, "offscreen")
            self.assertNotIn("QT_QPA_PLATFORM", os.environ)

    def test_isolated_test_run_keeps_offscreen_platform(self) -> None:
        with patch.dict(
            os.environ,
            {"QT_QPA_PLATFORM": "offscreen", "QORVEX_ISOLATED_TEST_RUN": "1"},
            clear=False,
        ):
            cleared = ensure_desktop_qt_platform()
            self.assertIsNone(cleared)
            self.assertEqual(os.environ.get("QT_QPA_PLATFORM"), "offscreen")

    def test_launcher_script_clears_offscreen_and_blocks_second_instance(self) -> None:
        text = (REPO / "scripts" / "launch_nifty_desktop.ps1").read_text(encoding="utf-8")
        self.assertIn("QT_QPA_PLATFORM", text)
        self.assertIn("offscreen", text)
        self.assertIn("not starting a second instance", text)


class ReadinessPresentationTests(unittest.TestCase):
    def test_missing_engine_payload_is_unavailable_not_ready(self) -> None:
        snap = _minimal_dashboard(execution_readiness=None)
        rows = dict((label, text) for label, text, _kind in _execution_readiness_rows(snap))
        self.assertEqual(rows["Readiness Source"], "UNAVAILABLE — engine health missing")
        self.assertEqual(rows["B Account Data"], "UNAVAILABLE — genuine broker evidence absent")
        self.assertEqual(rows["Exec Ready"], "NOT_READY")
        self.assertNotEqual(rows["A Market Data"], "READY")

    def test_disconnected_engine_is_honest(self) -> None:
        snap = _minimal_dashboard(
            trading_engine_status="DISCONNECTED (engine unreachable)",
            execution_readiness=default_offline_readiness().to_dict(),
        )
        rows = dict((label, text) for label, text, _kind in _execution_readiness_rows(snap))
        self.assertEqual(rows["Observe"], "UNAVAILABLE")
        self.assertEqual(rows["Exec Ready"], "NOT_READY")
        self.assertIn("UNAVAILABLE", rows["Readiness Source"])

    def test_engine_payload_drives_seven_pillars_and_reasons(self) -> None:
        payload = default_offline_readiness().to_dict()
        snap = _minimal_dashboard(execution_readiness=payload)
        rows = _execution_readiness_rows(snap)
        labels = [row[0] for row in rows]
        for needed in (
            "A Market Data",
            "B Account Data",
            "C Risk Profile",
            "D Broker Auth",
            "E Order Exec",
            "F Emergency Stop",
            "G Compliance",
        ):
            self.assertIn(needed, labels)
        by_label = {label: text for label, text, _kind in rows}
        self.assertEqual(by_label["Readiness Source"], "ENGINE /api/health")
        self.assertIn("NOT_READY", by_label["A Market Data"])
        self.assertIn("broker_account_unavailable", by_label["B Account Data"])
        self.assertIn("BLOCKED", by_label["E Order Exec"])
        self.assertIn("order_execution_disabled", by_label["E Order Exec"])
        self.assertEqual(by_label["Exec Ready"], "NOT_READY")
        self.assertEqual(by_label["Observe"], "AVAILABLE")
        self.assertEqual(by_label["Genuine Account"], "UNAVAILABLE")
        self.assertEqual(by_label["Funds/Margin"], "UNAVAILABLE")

    def test_mock_account_freshness_is_not_shown_as_genuine(self) -> None:
        payload = default_offline_readiness().to_dict()
        payload["ui_status"]["account_data_freshness"] = "MOCK_OFFLINE"
        snap = _minimal_dashboard(execution_readiness=payload)
        rows = dict((label, text) for label, text, _kind in _execution_readiness_rows(snap))
        self.assertIn("simulated account is not genuine", rows["Account Evidence"])
        self.assertNotIn("MOCK_OFFLINE", rows["Account Evidence"])

    def test_dashboard_summary_stays_compact(self) -> None:
        snap = _minimal_dashboard(execution_readiness=default_offline_readiness().to_dict())
        labels = [row[0] for row in _execution_readiness_summary_rows(snap)]
        self.assertEqual(
            labels,
            ["Readiness Source", "A Market Data", "B Account Data", "Exec Ready", "Observe"],
        )
        compact = [row[0] for row in _execution_readiness_compact_rows(snap)]
        self.assertEqual(compact, ["Exec Ready", "Observe"])

    def test_system_health_workbench_is_tall_enough_for_pillars(self) -> None:
        text = (REPO / "src" / "qorvex_ui" / "screens.py").read_text(encoding="utf-8")
        self.assertIn("self.diag_tabs.setMaximumHeight(280)", text)
        self.assertIn('("Safety", self.tab_safety_matrix, True)', text)
        self.assertIn("DISABLED — TRANSIENT_KITE_MEMORY", text)
        self.assertNotIn('("Kite Persist", "DISABLED" if snap.persistence_enabled is False', text)
        self.assertIn("Exec Ready {compact.get('Exec Ready', 'NOT_READY')}", text)
        self.assertIn('self.lbl_rsk_summary.setText(f"{ready_note}\\nRisk Summary:', text)
        self.assertIn('self.tw_kpi_risk.sub.setText(f"{confirm_short} • Exec {exec_txt} • Obs {obs_txt}")', text)
        self.assertIn("self.rsk_scroll = QScrollArea()", text)
        self.assertIn("ctx_split.setSizes([110, 150, 200])", text)
        self.assertIn("QScrollArea {{ background:", text)
        self.assertIn("REJECTED — STALE or unverified market evidence", text)
        self.assertIn("Engine Bars", text)

    def test_stale_weekend_evidence_is_not_execution_eligible(self) -> None:
        from src.qorvex_ui.screens import _exec_eligibility_text, _quote_freshness_display

        snap = _minimal_dashboard(
            tick_age_display="19422.4s",
            market_session_status="WEEKEND (CLOSED)",
            candle_freshness_status="OK (forming 1m=0, 5m=0)",
            latest_1m_timestamp="NOT AVAILABLE",
        )
        freshness = _quote_freshness_display(snap)
        self.assertTrue(freshness.startswith("STALE"))
        self.assertIn("market closed", freshness)
        self.assertIn("collector=OK (forming 1m=0, 5m=0)", freshness)
        self.assertEqual(
            _exec_eligibility_text(snap, engine_freshness="STALE"),
            "REJECTED — STALE or unverified market evidence",
        )
        rows = dict((label, text) for label, text, _kind in _execution_readiness_rows(snap))
        self.assertIn("STALE", rows["Quote Fresh"])
        self.assertNotEqual(rows["Quote Fresh"].split("|")[0].strip(), "OK (forming 1m=0, 5m=0)")

    def test_ready_overall_without_execution_ready_is_refused(self) -> None:
        payload = default_offline_readiness().to_dict()
        payload["overall"] = "READY"
        payload["execution_ready"] = False
        snap = _minimal_dashboard(execution_readiness=payload)
        rows = dict((label, text) for label, text, _kind in _execution_readiness_rows(snap))
        self.assertIn("NOT_READY", rows["Exec Ready Guard"])


class RemoteReadinessAttachmentTests(unittest.TestCase):
    def test_disconnected_dashboard_clears_readiness(self) -> None:
        class Local:
            def read_dashboard(self):
                return _minimal_dashboard(execution_readiness={"overall": "READY"})

        boundary = RemoteDeskEngineBoundary("http://127.0.0.1:9", local_boundary=Local())
        with patch.object(boundary, "_fetch_engine_snapshot", return_value=None):
            snap = boundary.read_dashboard()
        self.assertIsNone(snap.execution_readiness)
        self.assertIn("DISCONNECTED", snap.trading_engine_status)

    def test_connected_dashboard_copies_health_readiness(self) -> None:
        payload = default_offline_readiness().to_dict()

        class Local:
            def read_dashboard(self):
                return _minimal_dashboard()

        boundary = RemoteDeskEngineBoundary("http://127.0.0.1:8765", local_boundary=Local())
        boundary._last_health = {"execution_readiness": payload, "app_state": "IDLE", "pid": 5248}
        snap = boundary.read_dashboard(snap={"app_state": "IDLE"})
        self.assertEqual(snap.execution_readiness["overall"], "NOT_READY")
        self.assertEqual(len(snap.execution_readiness["pillars"]), 7)


if __name__ == "__main__":
    unittest.main()
