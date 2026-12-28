"""Focused tests for Phase 6 Stage 2: Live Operational Dashboard Integration.

Offline only: uses temporary JSONL logs, verified test calendar, and test doubles.
No Kite connection, no PostgreSQL connection, no broker orders.
"""

from __future__ import annotations

import json
import tempfile
import tkinter as tk
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desktop_app.app import NiftyDesktopApp
from src.desktop_app.boundary import LocalDeskEngineBoundary
from src.desktop_app.models import (
    DATA_SOURCE_READ_ONLY,
    DATA_SOURCE_UNAVAILABLE,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.integrations.kite.feed_health import (
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    HEALTH_PERSISTENCE_DEGRADED,
    HEALTH_UNKNOWN,
)
from src.market_data.calendar import (
    CalendarEntry,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
)

IST = ZoneInfo("Asia/Kolkata")


def _test_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2099, 3, 2),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="test",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2099, 3, 2), date(2099, 3, 2)),),
        default_source="test",
    )


def _valid_status(now: datetime, *, tick_age_s: float = 2.0) -> dict:
    return {
        "symbol": "NIFTY",
        "connected": True,
        "last_tick_at": (now - timedelta(seconds=tick_age_s)).isoformat(),
        "accepted_ticks": 420,
        "rejected_ticks": 0,
        "late_ticks": 0,
        "dropped_ticks": 0,
        "disconnect_count": 0,
        "reconnect_attempts": 0,
        "latest_price": "25642.75",
        "forming_1m": 1,
        "forming_5m": 1,
        "completed_1m": 5,
        "completed_5m": 1,
        "latest_1m_timestamp": (
            now.replace(second=0, microsecond=0) - timedelta(minutes=1)
        ).isoformat(),
        "latest_5m_timestamp": (
            now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
            - timedelta(minutes=5)
        ).isoformat(),
        "persistence_enabled": True,
        "persistence_healthy": True,
        "persisted_candles": 6,
        "unpersisted_candles": 0,
        "overflow_events": 0,
        "capacity_exhausted": False,
        "last_persistence_error": None,
        "reconciliation_enabled": True,
        "reconcile_healthy": True,
        "session_expired": False,
        "caught_up": True,
        "pending_windows": 0,
        "retry_pending_windows": 0,
        "failed_windows": 0,
        "reconcile_errors": 0,
        "historical_api_calls_failed": 0,
        "unresolved_gap_windows": 0,
        "unresolved_missing_bars": 0,
        "exhausted_gap_windows": 0,
        "calendar_coverage_unknown": False,
    }


def _write_status(root: Path, status: dict) -> None:
    p = root / "logs" / "nifty_collector_status.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"event": "status", "status": status}) + "\n", encoding="utf-8")


def _write_alerts(root: Path, alerts: list[dict]) -> None:
    p = root / "logs" / "nifty_monitoring_alerts.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        "\n".join(json.dumps(a) for a in alerts) + "\n",
        encoding="utf-8",
    )


class Stage2TelemetryMappingTests(unittest.TestCase):
    def test_genuine_telemetry_snapshot_mapping(self) -> None:
        now = datetime(2099, 3, 2, 10, 20, 10, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_status(root, _valid_status(now, tick_age_s=2.0))
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                calendar=_test_calendar(),
                now_fn=lambda: now,
            )
            snap = boundary.read_dashboard()
            # M4A data compliance: the price in the status log is never surfaced.
            self.assertEqual(snap.nifty_spot, "NOT AVAILABLE")
            self.assertEqual(snap.tick_age_display, "2.0s")
            self.assertEqual(snap.accepted_ticks, 420)
            self.assertEqual(snap.market_data_connection, "CONNECTED")
            self.assertEqual(snap.feed_overall_state, HEALTH_HEALTHY)
            self.assertTrue(snap.persistence_enabled)
            self.assertEqual(snap.persisted_candles, 6)
            self.assertEqual(snap.unpersisted_candles, 0)
            self.assertEqual(snap.market_data_source, DATA_SOURCE_READ_ONLY)

    def test_missing_and_malformed_telemetry_fail_closed(self) -> None:
        now = datetime(2099, 3, 2, 10, 20, 10, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                calendar=_test_calendar(),
                now_fn=lambda: now,
            )
            missing = boundary.read_dashboard()
            self.assertEqual(missing.telemetry_status, "UNAVAILABLE")
            self.assertEqual(missing.nifty_spot, "NOT AVAILABLE")
            self.assertEqual(missing.feed_overall_state, HEALTH_UNKNOWN)
            self.assertEqual(missing.market_data_source, DATA_SOURCE_UNAVAILABLE)

            status_path = root / "logs" / "nifty_collector_status.jsonl"
            status_path.parent.mkdir(parents=True, exist_ok=True)
            status_path.write_text("{corrupt json\n", encoding="utf-8")
            malformed = boundary.read_dashboard()
            self.assertEqual(malformed.telemetry_status, "MALFORMED")
            self.assertEqual(malformed.feed_overall_state, HEALTH_UNKNOWN)
            self.assertIn("collector_status_malformed", malformed.health_reasons)

    def test_stale_telemetry_and_disconnected_collector(self) -> None:
        now = datetime(2099, 3, 2, 10, 20, 10, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stale = _valid_status(now, tick_age_s=25.0)
            _write_status(root, stale)
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                calendar=_test_calendar(),
                now_fn=lambda: now,
            )
            snap_stale = boundary.read_dashboard()
            self.assertEqual(snap_stale.feed_overall_state, HEALTH_FEED_STALE)
            self.assertIn("tick_stream_stale", snap_stale.health_reasons)

            disconn = _valid_status(now, tick_age_s=2.0)
            disconn["connected"] = False
            _write_status(root, disconn)
            snap_disc = boundary.read_dashboard()
            self.assertEqual(snap_disc.feed_overall_state, HEALTH_FEED_DISCONNECTED)
            self.assertEqual(snap_disc.market_data_connection, "DISCONNECTED")

    def test_persistence_failure_and_recovery_failure_visibility(self) -> None:
        now = datetime(2099, 3, 2, 10, 20, 10, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_persist = _valid_status(now, tick_age_s=2.0)
            bad_persist["persistence_healthy"] = False
            bad_persist["last_persistence_error"] = "db_write_timeout"
            _write_status(root, bad_persist)
            _write_alerts(
                root,
                [
                    {
                        "event_type": "COLLECTOR_RESTART_INITIATED",
                        "severity": "WARNING",
                        "source": "nifty_monitoring",
                        "message": "Restart attempt 1",
                        "occurred_at": now.isoformat(),
                    },
                    {
                        "event_type": "RECOVERY_FAILED",
                        "severity": "CRITICAL",
                        "source": "nifty_monitoring",
                        "message": "Exhausted 5 attempts",
                        "occurred_at": now.isoformat(),
                    },
                ],
            )
            boundary = LocalDeskEngineBoundary(
                project_root=root,
                calendar=_test_calendar(),
                now_fn=lambda: now,
            )
            snap = boundary.read_dashboard()
            self.assertEqual(snap.feed_overall_state, HEALTH_PERSISTENCE_DEGRADED)
            self.assertEqual(snap.last_persistence_error, "db_write_timeout")
            self.assertEqual(snap.supervisor_state, "RECOVERY_FAILED")
            self.assertTrue(snap.recovery_failed)
            self.assertEqual(snap.recovery_attempt_count, 1)
            self.assertEqual(len(snap.recent_events), 2)


class _FlakyBoundary(LocalDeskEngineBoundary):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.fail_next = False

    def read_dashboard(self):
        if self.fail_next:
            raise RuntimeError("simulated transient read failure")
        return super().read_dashboard()


class Stage2UiResilienceTests(unittest.TestCase):
    def test_refresh_error_keeps_ui_responsive_and_close_preserves_lock(self) -> None:
        now = datetime(2099, 3, 2, 10, 20, 10, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pref_path = root / "ui_prefs.json"
            lock_path = root / "logs" / "nifty_collector_supervisor.lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path.write_text(json.dumps({"pid": 99999}), encoding="utf-8")
            _write_status(root, _valid_status(now, tick_age_s=2.0))

            boundary = _FlakyBoundary(
                project_root=root,
                calendar=_test_calendar(),
                now_fn=lambda: now,
            )
            tk_root = tk.Tk()
            tk_root.withdraw()
            app = NiftyDesktopApp(
                boundary=boundary,
                preferences_path=pref_path,
                root=tk_root,
            )
            try:
                boundary.fail_next = True
                app.refresh()
                tk_root.update_idletasks()
                self.assertIn("Refresh error", app._status_label.cget("text"))
            finally:
                app.close()
                tk_root.destroy()
                del app, tk_root
                import gc
                gc.collect()

            self.assertTrue(lock_path.exists())
            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
