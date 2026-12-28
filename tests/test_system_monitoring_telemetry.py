"""System & Monitoring collector telemetry: mapping, boundary, remote pass-through and UI.

Synthetic status records in temporary directories only; no production logs or databases.
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PySide6.QtWidgets import QApplication, QScrollArea

from src.desktop_app.boundary import LocalDeskEngineBoundary, build_collector_telemetry
from src.desktop_app.models import CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED, CollectorTelemetryDetail
from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.qorvex_ui.screens import TELEMETRY_NA, SystemMonitoringScreen
from src.qorvex_ui.widgets import badge_palette

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 21, 11, 0, 0, tzinfo=IST)


def setUpModule() -> None:
    isolation.install()


def _qt_app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv)


def _full_status() -> dict:
    return {
        "connected": True,
        "last_tick_at": "2026-12-21T10:59:58+05:30",
        "latest_price": 24100.5,
        "validated_ticks": 1200,
        "accepted_ticks": 1100,
        "rejected_ticks": 100,
        "issue_counts": {"duplicate_tick": 80, "late_tick": 15, "out_of_order_timestamp": 5},
        "late_ticks": 15,
        "late_ticks_by_timeframe": {"1m": 15, "5m": 3},
        "dropped_ticks": 0,
        "disconnect_count": 1,
        "reconnect_attempts": 2,
        "forming_1m": 1, "forming_5m": 1, "completed_1m": 90, "completed_5m": 18,
        "latest_1m_timestamp": "2026-12-21T10:58:00+05:30",
        "latest_5m_timestamp": "2026-12-21T10:50:00+05:30",
        "rejected_candle_enqueues": 0,
        "backpressure_active": False,
        "backpressure_episodes": 1,
        "backpressure_recoveries": 1,
        "backpressure_dropped_ticks": 0,
        "persistence_enabled": True,
        "persistence_healthy": True,
        "persisted_candles": 108,
        "unpersisted_candles": 0,
        "rejected_enqueues": 0,
        "max_pending_candles": 512,
        "capacity_exhausted": False,
        "overflow_events": 0,
        "pending_timestamps": [],
        "last_persistence_error": None,
        "reconciliation_enabled": True,
        "reconcile_healthy": True,
        "reconcile_runs": 12,
        "sweep_runs": 11,
        "last_sweep_at": "2026-12-21T10:55:05+05:30",
        "gaps_detected_1m": 2, "gaps_detected_5m": 0,
        "bars_inserted_1m": 2, "bars_inserted_5m": 0,
        "bars_upgraded_1m": 30, "bars_upgraded_5m": 6,
        "bars_skipped_1m": 50, "bars_skipped_5m": 10,
        "bars_failed_1m": 0, "bars_failed_5m": 0,
        "historical_api_calls_total": 24,
        "historical_api_calls_succeeded": 24,
        "historical_api_calls_failed": 0,
        "reconcile_errors": 0, "pending_windows": 0, "failed_windows": 0,
        "session_expired": False, "caught_up": True,
        "sweep_history": [
            {"started_at": "2026-12-21T10:50:05+05:30", "completed_at": "2026-12-21T10:50:07+05:30",
             "window_start": "a", "window_end": "b", "outcome": "completed", "skip_reason": None,
             "windows_queued": 1, "error": None},
            {"started_at": "2026-12-21T10:55:05+05:30", "completed_at": "2026-12-21T10:55:06+05:30",
             "window_start": "c", "window_end": "d", "outcome": "skipped", "skip_reason": "no_gaps",
             "windows_queued": 0, "error": None},
        ],
    }


def _older_status() -> dict:
    """Pre-instrumentation record: no breakdowns, backpressure, sweep history or API totals."""
    return {
        "connected": True,
        "accepted_ticks": 400,
        "rejected_ticks": 10,
        "late_ticks": 2,
        "dropped_ticks": 0,
        "disconnect_count": 0,
        "reconnect_attempts": 0,
        "persistence_enabled": True,
        "persisted_candles": 40,
        "unpersisted_candles": 0,
    }


def _write_status(root: Path, status: dict | None, *, raw: str | None = None) -> None:
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    line = raw if raw is not None else json.dumps({"event": "status", "status": status})
    (logs / "nifty_collector_status.jsonl").write_text(line + "\n", encoding="utf-8")


class CollectorTelemetryMappingTests(unittest.TestCase):
    def test_complete_mapping(self) -> None:
        t = build_collector_telemetry(_full_status())
        self.assertIsInstance(t, CollectorTelemetryDetail)
        self.assertEqual((t.validated_ticks, t.accepted_ticks, t.rejected_ticks), (1200, 1100, 100))
        self.assertEqual(t.duplicate_ticks, 80)
        self.assertEqual((t.late_ticks, t.late_ticks_1m, t.late_ticks_5m), (15, 15, 3))
        self.assertEqual((t.disconnect_count, t.reconnect_attempts), (1, 2))
        self.assertEqual(
            t.issue_counts, (("duplicate_tick", 80), ("late_tick", 15), ("out_of_order_timestamp", 5))
        )
        self.assertEqual((t.persisted_candles, t.unpersisted_candles), (108, 0))
        self.assertEqual((t.pending_timestamp_count, t.max_pending_candles), (0, 512))
        self.assertIs(t.capacity_exhausted, False)
        self.assertIs(t.backpressure_active, False)
        self.assertEqual((t.backpressure_episodes, t.backpressure_recoveries), (1, 1))
        self.assertEqual((t.reconcile_runs, t.sweep_runs), (12, 11))
        self.assertEqual(t.last_sweep_at, "2026-12-21T10:55:05+05:30")
        self.assertEqual(t.last_sweep_outcome, "skipped")
        self.assertEqual((t.gaps_detected_1m, t.gaps_detected_5m), (2, 0))
        self.assertEqual((t.bars_upgraded_1m, t.bars_upgraded_5m), (30, 6))
        self.assertEqual(
            (t.historical_api_calls_total, t.historical_api_calls_succeeded, t.historical_api_calls_failed),
            (24, 24, 0),
        )
        self.assertEqual(t.clock_diagnostics, CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED)

    def test_non_dict_summary_returns_none(self) -> None:
        for bad in (None, [], "status", 7):
            self.assertIsNone(build_collector_telemetry(bad))

    def test_missing_fields_are_none_never_zero(self) -> None:
        t = build_collector_telemetry({})
        self.assertIsNotNone(t)
        for name in (
            "validated_ticks", "accepted_ticks", "duplicate_ticks", "rejected_ticks", "dropped_ticks",
            "late_ticks", "late_ticks_1m", "late_ticks_5m", "disconnect_count", "issue_counts",
            "persisted_candles", "pending_timestamp_count", "capacity_exhausted", "backpressure_active",
            "sweep_runs", "last_sweep_at", "sweep_history", "historical_api_calls_total",
            "bars_inserted_1m", "degraded_subsystems",
        ):
            self.assertIsNone(getattr(t, name), name)

    def test_malformed_fields_are_none(self) -> None:
        status = _full_status()
        status.update({
            "accepted_ticks": "abc",
            "rejected_ticks": -4,
            "validated_ticks": True,
            "late_ticks_by_timeframe": ["1m", 3],
            "issue_counts": "duplicate_tick=3",
            "pending_timestamps": "2026-12-21T10:00",
            "capacity_exhausted": "yes",
            "backpressure_active": 1,
            "sweep_history": {"outcome": "completed"},
            "historical_api_calls_total": 2.5,
        })
        t = build_collector_telemetry(status)
        for name in (
            "accepted_ticks", "rejected_ticks", "validated_ticks", "late_ticks_1m", "late_ticks_5m",
            "issue_counts", "pending_timestamp_count", "capacity_exhausted", "backpressure_active",
            "sweep_history", "last_sweep_outcome", "historical_api_calls_total",
        ):
            self.assertIsNone(getattr(t, name), name)
        self.assertEqual(t.late_ticks, 15)

    def test_malformed_issue_entries_are_skipped(self) -> None:
        status = {"issue_counts": {"late_tick": 4, "duplicate_tick": "x", "invalid_tick": -1}}
        t = build_collector_telemetry(status)
        self.assertEqual(t.issue_counts, (("late_tick", 4),))

    def test_older_status_record(self) -> None:
        t = build_collector_telemetry(_older_status())
        self.assertEqual((t.accepted_ticks, t.rejected_ticks, t.late_ticks), (400, 10, 2))
        self.assertEqual(t.persisted_candles, 40)
        self.assertIsNone(t.validated_ticks)
        self.assertIsNone(t.late_ticks_1m)
        self.assertIsNone(t.backpressure_active)
        self.assertIsNone(t.sweep_history)
        self.assertIsNone(t.historical_api_calls_total)
        self.assertIsNone(t.duplicate_ticks)

    def test_duplicate_tick_fallback(self) -> None:
        self.assertEqual(build_collector_telemetry({"duplicate_ticks": 9}).duplicate_ticks, 9)
        self.assertEqual(
            build_collector_telemetry({"issue_counts": {"duplicate_tick": 7}}).duplicate_ticks, 7
        )
        self.assertEqual(
            build_collector_telemetry({"duplicate_ticks": 9, "issue_counts": {"duplicate_tick": 7}}).duplicate_ticks,
            9,
        )
        self.assertEqual(build_collector_telemetry({"issue_counts": {"late_tick": 1}}).duplicate_ticks, 0)
        self.assertIsNone(build_collector_telemetry({"accepted_ticks": 3}).duplicate_ticks)

    def test_late_tick_timeframe_breakdown(self) -> None:
        t = build_collector_telemetry({"late_ticks": 6, "late_ticks_by_timeframe": {"1m": 6}})
        self.assertEqual((t.late_ticks, t.late_ticks_1m, t.late_ticks_5m), (6, 6, None))

    def test_sweep_history_empty_and_populated(self) -> None:
        empty = build_collector_telemetry({"sweep_history": []})
        self.assertEqual(empty.sweep_history, ())
        self.assertIsNone(empty.last_sweep_outcome)

        many = [{"outcome": f"o{i}", "windows_queued": i} for i in range(15)] + ["junk"]
        t = build_collector_telemetry({"sweep_history": many})
        self.assertEqual(len(t.sweep_history), 9)  # last 10 raw entries, the junk one skipped
        self.assertEqual(t.last_sweep_outcome, "o14")
        self.assertEqual(t.sweep_history[-1].windows_queued, 14)

    def test_persistence_disabled(self) -> None:
        t = build_collector_telemetry({"persistence_enabled": False, "persistence_healthy": True})
        self.assertIs(t.persistence_enabled, False)
        self.assertIsNone(t.persisted_candles)
        self.assertIsNone(t.unpersisted_candles)
        self.assertIsNone(t.max_pending_candles)

    def test_secret_redaction(self) -> None:
        status = {
            "last_persistence_error": (
                "connect failed postgresql://desk:hunter2@db.local/ops password=hunter2 access_token=TOK123"
            ),
            "sweep_history": [{"outcome": "failed", "error": "api_secret=SEC999 token: ABCDEF"}],
        }
        t = build_collector_telemetry(status)
        for secret in ("hunter2", "TOK123", "desk:"):
            self.assertNotIn(secret, t.last_persistence_error)
        self.assertIn("[REDACTED]", t.last_persistence_error)
        self.assertNotIn("SEC999", t.sweep_history[0].error)
        self.assertNotIn("ABCDEF", t.sweep_history[0].error)


class BoundaryTelemetryTests(unittest.TestCase):
    def _boundary(self, root: Path) -> LocalDeskEngineBoundary:
        isolation.assert_outside_protected(self, root)
        return LocalDeskEngineBoundary(project_root=root, now_fn=lambda: NOW)

    def test_missing_status_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dash = self._boundary(Path(tmp)).read_dashboard()
            self.assertIsNone(dash.collector_telemetry)

    def test_malformed_status_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_status(root, None, raw="{not json")
            self.assertIsNone(self._boundary(root).read_dashboard().collector_telemetry)
            _write_status(root, None, raw=json.dumps({"event": "status", "status": "bad"}))
            self.assertIsNone(self._boundary(root).read_dashboard().collector_telemetry)

    def test_valid_status_file_populates_telemetry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_status(root, _full_status())
            dash = self._boundary(root).read_dashboard()
            t = dash.collector_telemetry
            self.assertIsNotNone(t)
            self.assertEqual(t.accepted_ticks, dash.accepted_ticks)
            self.assertEqual(t.duplicate_ticks, dash.duplicate_ticks)
            self.assertEqual(t.historical_api_calls_total, 24)
            self.assertIsInstance(t.degraded_subsystems, tuple)

    def test_remote_snapshot_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_status(root, _full_status())
            local = self._boundary(root)
            remote = RemoteDeskEngineBoundary(
                "http://127.0.0.1:9", local_boundary=local, timeout_seconds=0.2, now_fn=lambda: NOW
            )
            expected = local.read_dashboard().collector_telemetry
            unreachable = remote.read_dashboard(snap=None)
            attached = remote.read_dashboard(snap={"app_state": "RUNNING"})
            self.assertEqual(unreachable.collector_telemetry, expected)
            self.assertEqual(attached.collector_telemetry, expected)


class SystemMonitoringTelemetryUiTests(unittest.TestCase):
    ENGINE_KEYS = {"Engine State", "Heartbeat", "Decision Cycles", "Risk / Exec Gate"}
    SAFETY_KEYS = {
        "Owner Risk", "Runtime Confirm", "Execution Gates", "Data / Options",
        "Readiness Source", "A Market Data", "B Account Data", "C Risk Profile",
        "D Broker Auth", "E Order Exec", "F Emergency Stop", "G Compliance",
        "Exec Ready", "Observe", "Quote Fresh",
        "Account Identity", "Account Funds", "Account Margin", "Account Positions",
        "Account Orders", "Account P&L", "Account Freshness", "Account Recon",
        "Unified Account", "Unified Market", "Unified Historical",
    }

    def setUp(self) -> None:
        _qt_app()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, root)
        self.base = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: NOW).read_dashboard()
        self.populated = replace(self.base, collector_telemetry=build_collector_telemetry(_full_status()))

    def _cell(self, matrix, key: str) -> str:
        return matrix._cells[key].text()

    def test_populated_telemetry(self) -> None:
        sm = SystemMonitoringScreen()
        sm.render(self.populated)
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Ticks Accepted / Valid"), "1100 / 1200")
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Duplicate Ticks"), "80")
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Late Ticks (1m / 5m)"), "15 (15 / 3)")
        self.assertIn("skipped", self._cell(sm.tab_mkt_matrix, "Last Sweep"))
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Hist API Tot/OK/Fail"), "24 / 24 / 0")
        self.assertIn("duplicate_tick=80", self._cell(sm.tab_mkt_matrix, "Issue Breakdown"))
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Pending / Max Pending"), "0 / 512")
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Backpressure"), "INACTIVE")
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Issue: Late Tick"), "15")
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Issue: Invalid Tick"), "0")
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Clock / Timestamp"), CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED)

    def test_unavailable_telemetry_shows_na(self) -> None:
        sm = SystemMonitoringScreen()
        sm.render(replace(self.base, collector_telemetry=None))
        for key in ("Ticks Accepted / Valid", "Duplicate Ticks", "Last Sweep", "Hist API Tot/OK/Fail"):
            self.assertEqual(self._cell(sm.tab_mkt_matrix, key), TELEMETRY_NA)
        for key in ("Candles Persisted", "Backpressure", "Capacity Exhausted"):
            self.assertEqual(self._cell(sm.tab_infra_matrix, key), TELEMETRY_NA)
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Issue: Duplicate"), TELEMETRY_NA)
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Degraded Subsystems"), TELEMETRY_NA)
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Clock / Timestamp"), CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED)

    def test_partial_telemetry_shows_na_not_zero(self) -> None:
        sm = SystemMonitoringScreen()
        sm.render(replace(self.base, collector_telemetry=build_collector_telemetry(_older_status())))
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Ticks Accepted / Valid"), "400 / N/A")
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Late Ticks (1m / 5m)"), "2 (N/A / N/A)")
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Backpressure"), TELEMETRY_NA)

    def test_repeated_refresh_keeps_fixed_keys(self) -> None:
        sm = SystemMonitoringScreen()
        sm.render(replace(self.base, collector_telemetry=None))
        keys = {name: set(m._cells) for name, m in (
            ("mkt", sm.tab_mkt_matrix), ("infra", sm.tab_infra_matrix), ("diag", sm.tab_diag_matrix))}
        sm.render(self.populated)
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Duplicate Ticks"), "80")
        updated = copy.deepcopy(_full_status())
        updated["issue_counts"]["duplicate_tick"] = 81
        sm.render(replace(self.base, collector_telemetry=build_collector_telemetry(updated)))
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Duplicate Ticks"), "81")
        sm.render(replace(self.base, collector_telemetry=None))
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Duplicate Ticks"), TELEMETRY_NA)
        for name, m in (("mkt", sm.tab_mkt_matrix), ("infra", sm.tab_infra_matrix), ("diag", sm.tab_diag_matrix)):
            self.assertEqual(set(m._cells), keys[name])

    def test_degraded_state_presentation(self) -> None:
        status = _full_status()
        status.update({
            "capacity_exhausted": True, "overflow_events": 3, "backpressure_active": True,
            "historical_api_calls_failed": 2, "bars_failed_1m": 1,
            "last_persistence_error": "write failed password=hunter2",
        })
        snap = replace(
            self.base,
            collector_telemetry=replace(build_collector_telemetry(status), degraded_subsystems=("persistence",)),
            last_persistence_error="write failed password=hunter2",
        )
        sm = SystemMonitoringScreen()
        sm.render(snap)
        crimson = badge_palette("CRITICAL")[2]
        amber = badge_palette("AMBER")[2]
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Capacity Exhausted"), "YES")
        self.assertIn(crimson, sm.tab_infra_matrix._cells["Capacity Exhausted"].styleSheet())
        self.assertIn(crimson, sm.tab_infra_matrix._cells["Overflow Events"].styleSheet())
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Backpressure"), "ACTIVE")
        self.assertIn(crimson, sm.tab_infra_matrix._cells["Backpressure"].styleSheet())
        self.assertIn(amber, sm.tab_mkt_matrix._cells["Hist API Tot/OK/Fail"].styleSheet())
        self.assertIn(crimson, sm.tab_mkt_matrix._cells["Bars Failed 1m/5m"].styleSheet())
        self.assertEqual(self._cell(sm.tab_diag_matrix, "Degraded Subsystems"), "persistence")
        for matrix, key in ((sm.tab_infra_matrix, "Persistence Error"), (sm.tab_diag_matrix, "Persist Error")):
            self.assertNotIn("hunter2", self._cell(matrix, key))

    def test_persistence_disabled_presentation(self) -> None:
        snap = replace(
            self.base,
            persistence_enabled=False,
            collector_telemetry=build_collector_telemetry({"persistence_enabled": False}),
        )
        sm = SystemMonitoringScreen()
        sm.render(snap)
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Persistence Health"), "DISABLED")
        self.assertEqual(self._cell(sm.tab_infra_matrix, "Candles Persisted"), TELEMETRY_NA)

    def test_engine_and_safety_tabs_unchanged(self) -> None:
        sm = SystemMonitoringScreen()
        sm.render(self.populated)
        self.assertEqual(sm.diag_tabs.count(), 5)
        self.assertEqual(
            [sm.diag_tabs.tabText(i) for i in range(5)],
            ["Infrastructure", "Engine", "Market Data", "Safety", "Diagnostics"],
        )
        self.assertEqual(set(sm.tab_engine_matrix._cells), self.ENGINE_KEYS)
        self.assertEqual(set(sm.tab_safety_matrix._cells), self.SAFETY_KEYS)
        self.assertEqual(sm.tab_engine_matrix._cols, 2)
        self.assertEqual(sm.tab_safety_matrix._cols, 2)
        self.assertEqual(sorted(sm._telemetry_scrolls), ["Diagnostics", "Infrastructure", "Market Data", "Safety"])
        for title, matrix in (("Market Data", sm.tab_mkt_matrix), ("Infrastructure", sm.tab_infra_matrix),
                              ("Diagnostics", sm.tab_diag_matrix), ("Safety", sm.tab_safety_matrix)):
            self.assertIs(sm._telemetry_scrolls[title].widget(), matrix)
        self.assertNotIsInstance(sm.tab_engine_matrix.parentWidget().parentWidget(), QScrollArea)
        self.assertIn("A Market Data", sm.tab_safety_matrix._cells)
        self.assertIn("Exec Ready", sm.tab_safety_matrix._cells)
        self.assertIn("REAL=False", self._cell(sm.tab_safety_matrix, "Execution Gates"))
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_market_data_tab_rejects_stale_collector_ok(self) -> None:
        snap = replace(
            self.populated,
            tick_age_display="19422.4s",
            market_session_status="WEEKEND (CLOSED)",
            candle_freshness_status="OK (forming 1m=0, 5m=0)",
            latest_1m_timestamp="NOT AVAILABLE",
            latest_5m_timestamp="NOT AVAILABLE",
        )

        def _bars(_tf: str):
            from src.desktop_app.models import CompletedBarsSnapshot

            return CompletedBarsSnapshot(
                symbol="NIFTY",
                timeframe="1m",
                bars=(),
                source="TRANSIENT_KITE_MEMORY",
                bar_source="kite_historical",
                last_bar_at="2026-12-24T15:29:00+05:30",
                age_seconds=135000.0,
                freshness="STALE",
                error=None,
            )

        sm = SystemMonitoringScreen(read_bars_fn=_bars)
        sm.render(snap)
        self.assertIn("STALE", self._cell(sm.tab_mkt_matrix, "Freshness"))
        self.assertIn("TRANSIENT_KITE_MEMORY", self._cell(sm.tab_mkt_matrix, "Engine Bars"))
        self.assertEqual(self._cell(sm.tab_mkt_matrix, "Engine Freshness"), "STALE")
        self.assertTrue(self._cell(sm.tab_mkt_matrix, "Exec Eligibility").startswith("REJECTED"))
        self.assertIn("TRANSIENT_KITE_MEMORY", self._cell(sm.tab_mkt_matrix, "Kite Persist"))


if __name__ == "__main__":
    unittest.main()
