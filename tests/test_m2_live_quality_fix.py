"""Acceptance tests for the M2 live quality fix: duplicate ticks, reconciliation status, dashboard text.

Synthetic, in-memory and temp-directory only. No database, broker, NFO or audit access.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from src.integrations.kite.candle_builder import LiveCandleBuilder
from src.integrations.kite.feed_health import (
    CONNECTION_CONNECTED,
    HEALTH_DATA_QUALITY_DEGRADED,
    HEALTH_HEALTHY,
    HEALTH_PERSISTENCE_DEGRADED,
    HEALTH_RECONCILIATION_DEGRADED,
    STATE_DEGRADED,
    STATE_HEALTHY,
    STATE_RECONCILING,
    FeedHealthConfig,
    OperationalFeedHealthMonitor,
    describe_data_quality,
    describe_feed_status,
)
from src.integrations.kite.live_quality import (
    ISSUE_DUPLICATE_TICK,
    ISSUE_INVALID_TICK,
    ISSUE_LATE_TICK,
    ISSUE_MISSING_EXCHANGE_TS,
    ISSUE_OUT_OF_ORDER,
    LiveFeedHealthMonitor,
)
from src.integrations.kite.persistence import PersistenceStatus
from src.market_data.calendar import (
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.market_data.session import IST
from src.monitoring.alerts import (
    ALERT_DATA_RECONCILIATION_INCOMPLETE,
    ALERT_DATA_RECONCILIATION_RECOVERED,
    AlertManager,
)
from src.monitoring.health import OperationalFeedMonitor
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.paper_trading.feed_gate import (
    KIND_FEED_HEALTH,
    REASON_FEED_UNHEALTHY,
    REASON_RECONCILIATION_INCOMPLETE,
)
from tests import isolation

DAY = date(2030, 1, 4)


def _healthy_summary(now: datetime) -> dict:
    """Collector status_summary() shape for a fresh, fully healthy feed."""
    return {
        "connection_state": CONNECTION_CONNECTED,
        "connected": True,
        "last_tick_at": (now - timedelta(seconds=2)).isoformat(),
        "accepted_ticks": 120,
        "rejected_ticks": 0,
        "duplicate_ticks": 0,
        "issue_counts": {},
        "late_ticks": 0,
        "dropped_ticks": 0,
        "disconnect_count": 0,
        "reconnect_attempts": 0,
        "stale_feed_events": 0,
        "latest_1m_timestamp": (now.replace(second=0, microsecond=0) - timedelta(minutes=1)).isoformat(),
        "latest_5m_timestamp": (
            now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0) - timedelta(minutes=5)
        ).isoformat(),
        "persistence_enabled": True,
        "persistence_healthy": True,
        "unpersisted_candles": 0,
        "persisted_candles": 10,
        "overflow_events": 0,
        "capacity_exhausted": False,
        "last_persistence_error": None,
        "reconciliation_enabled": True,
        "reconcile_healthy": True,
        "session_expired": False,
        "caught_up": True,
        "pending_windows": 0,
        "retry_pending_windows": 0,
        "in_flight_windows": 0,
        "failed_windows": 0,
        "reconcile_errors": 0,
        "historical_api_calls_failed": 0,
        "unresolved_gap_windows": 0,
        "unresolved_missing_bars": 0,
        "exhausted_gap_windows": 0,
        "calendar_coverage_unknown": False,
    }


def setUpModule() -> None:
    isolation.install()


def _calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(trading_date=DAY, session_type=SESSION_TYPE_REGULAR, open_time=time(9, 15),
                          close_time=time(15, 30), source="m2 fix test", verification_status=VERIFICATION_VERIFIED),
        ),
        verified_date_ranges=((DAY, DAY),),
    )


def _at(hh: int, mm: int = 0, ss: int = 0) -> datetime:
    return datetime(DAY.year, DAY.month, DAY.day, hh, mm, ss, tzinfo=IST)


def _summary(now: datetime, **overrides) -> dict:
    s = _healthy_summary(now)
    s.update(overrides)
    return s


def _raw(ts: datetime | None, price: float = 24000.0) -> dict:
    raw = {"instrument_token": 256265, "last_price": price, "mode": "full", "tradable": False}
    if ts is not None:
        raw["exchange_timestamp"] = ts
    return raw


@dataclass
class _StubPersistenceWorker:
    _status: PersistenceStatus

    def status(self) -> PersistenceStatus:
        return self._status


def _assessor() -> OperationalFeedHealthMonitor:
    return OperationalFeedHealthMonitor(
        _calendar(),
        config=FeedHealthConfig(stale_after=timedelta(seconds=15), candle_completion_grace=timedelta(seconds=5)),
    )


class _LiveTicks:
    """Real LiveFeedHealthMonitor + candle builder with a fresh, complete healthy tick history."""

    def __init__(self, now: datetime) -> None:
        self.now = now
        self.monitor = LiveFeedHealthMonitor()
        self.monitor.record_connect(at=_at(9, 14))
        self.builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        self.last_ts = now - timedelta(seconds=2)
        for ts in [_at(9, m, 10) for m in range(15, 21)] + [self.last_ts]:
            self.feed(_raw(ts), ts)

    def feed(self, raw: dict, received_at: datetime):
        tick = self.monitor.process_raw_tick(raw, "NIFTY", received_at=received_at)
        if tick is not None:
            self.builder.process_tick(tick)
        return tick

    def assess(self, assessor: OperationalFeedHealthMonitor, **kw):
        kw.setdefault("collector_summary", {"persistence_enabled": False, "reconciliation_enabled": False})
        return assessor.assess(as_of=self.now, monitor=self.monitor, candle_builder=self.builder, **kw)


class DuplicateTickHealthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assessor = _assessor()
        self.live = _LiveTicks(_at(9, 20, 15))

    def test_01_duplicate_only_ticks_do_not_degrade_feed(self) -> None:
        for _ in range(5):
            self.assertIsNone(self.live.feed(_raw(self.live.last_ts), self.live.now))
        report = self.live.assess(self.assessor)
        self.assertEqual(report.overall_state, HEALTH_HEALTHY)
        self.assertFalse(report.data_quality_health.degraded)
        self.assertNotIn("data_quality", report.degraded_subsystems)

    def test_02_duplicate_counts_remain_visible(self) -> None:
        for _ in range(3):
            self.live.feed(_raw(self.live.last_ts), self.live.now)
        snap = self.live.monitor.snapshot()
        self.assertEqual((snap.rejected_ticks, snap.duplicate_ticks, snap.genuine_rejected_ticks), (3, 3, 0))
        self.assertEqual(snap.issue_counts.get(ISSUE_DUPLICATE_TICK), 3)
        dq = self.live.assess(self.assessor).data_quality_health
        self.assertEqual((dq.rejected_ticks, dq.duplicate_ticks, dq.genuine_rejected_ticks), (3, 3, 0))
        report = self.live.assess(self.assessor)
        self.assertEqual(describe_data_quality(report), "OK (duplicate ticks ignored: 3)")

    def test_03_one_invalid_tick_degrades(self) -> None:
        self.live.feed(_raw(self.live.last_ts), self.live.now)  # duplicate alongside
        self.assertIsNone(self.live.feed({"instrument_token": 256265, "exchange_timestamp": self.live.now}, self.live.now))
        self.assertEqual(self.live.monitor.snapshot().issue_counts.get(ISSUE_INVALID_TICK), 1)
        report = self.live.assess(self.assessor)
        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertEqual(report.data_quality_health.genuine_rejected_ticks, 1)
        self.assertIn("invalid_tick=1", report.reasons)
        text = describe_feed_status(report)
        self.assertTrue(text.startswith("DATA_QUALITY_DEGRADED: invalid ticks detected (1)"), text)
        self.assertIn("duplicate ticks ignored: 1", text)

    def test_04_one_out_of_order_tick_degrades(self) -> None:
        older = self.live.last_ts - timedelta(seconds=30)
        self.assertIsNone(self.live.feed(_raw(older), self.live.now))
        report = self.live.assess(self.assessor)
        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertIn(f"{ISSUE_OUT_OF_ORDER}=1", report.reasons)
        self.assertIn("out-of-order ticks detected (1)", describe_data_quality(report))

    def test_05_missing_timestamp_remains_quality_failure(self) -> None:
        self.assertIsNone(self.live.feed(_raw(None), self.live.now))
        report = self.live.assess(self.assessor)
        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertIn(f"{ISSUE_MISSING_EXCHANGE_TS}=1", report.reasons)

    def test_05b_late_tick_remains_quality_failure(self) -> None:
        self.live.monitor.record_late_tick("NIFTY", self.live.now)
        report = self.live.assess(self.assessor)
        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertIn(f"{ISSUE_LATE_TICK}=1", report.reasons)

    def test_06_dropped_ticks_and_persistence_failures_keep_protection(self) -> None:
        self.live.feed(_raw(self.live.last_ts), self.live.now)
        report = self.live.assess(self.assessor, dropped_ticks=3)
        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertIn("dropped_ticks=3", report.reasons)

        worker = _StubPersistenceWorker(PersistenceStatus(
            persistence_healthy=False, persisted_candles=10, unpersisted_candles=4, queued_candles=4,
            retry_pending_candles=0, in_flight_candles=0, max_pending_candles=2000, capacity_exhausted=False,
            overflow_events=0, persistence_errors=1, last_persistence_error="db write failed",
            pending_timestamps=(), persistence_shutdown_clean=True,
        ))
        report = self.assessor.assess(
            as_of=self.live.now, monitor=self.live.monitor, candle_builder=self.live.builder,
            persistence_worker=worker, collector_summary={"reconciliation_enabled": False},
        )
        self.assertEqual(report.overall_state, HEALTH_PERSISTENCE_DEGRADED)

    def test_legacy_summary_without_duplicate_field_uses_issue_counts(self) -> None:
        now = _at(10, 0)
        summary = _summary(now, rejected_ticks=4, issue_counts={ISSUE_DUPLICATE_TICK: 4})
        summary.pop("duplicate_ticks", None)
        report = _assessor().assess(as_of=now, collector_summary=summary)
        self.assertEqual(report.overall_state, HEALTH_HEALTHY)
        self.assertEqual(report.data_quality_health.duplicate_ticks, 4)


class _Gate:
    def __init__(self, summary_fn) -> None:
        self.calendar = _calendar()
        self.alerts = AlertManager(sinks=[])
        self.monitor = OperationalFeedMonitor(
            calendar=self.calendar, alert_manager=self.alerts, db_probe=lambda: True, auth_probe=lambda: True,
        )
        self.summary_fn = summary_fn
        self.gate = PaperRunnerFeedGate(
            calendar=self.calendar, monitor=self.monitor,
            collector_provider=lambda now: (self.summary_fn(now), True),
        )

    def assess(self, now: datetime):
        return self.gate.assess(observation_time=now, now=now)


class PaperFeedGateTests(unittest.TestCase):
    def test_07_duplicate_only_telemetry_is_eligible(self) -> None:
        g = _Gate(lambda now: _summary(now, rejected_ticks=12, duplicate_ticks=12,
                                       issue_counts={ISSUE_DUPLICATE_TICK: 12}))
        d = g.assess(_at(10, 0))
        self.assertTrue(d.healthy, d)
        self.assertEqual(d.feed_state, HEALTH_HEALTHY)

    def test_08_genuine_invalid_data_is_rejected(self) -> None:
        for code in (ISSUE_INVALID_TICK, ISSUE_OUT_OF_ORDER, ISSUE_MISSING_EXCHANGE_TS):
            with self.subTest(code=code):
                g = _Gate(lambda now, c=code: _summary(now, rejected_ticks=13, duplicate_ticks=12,
                                                       issue_counts={ISSUE_DUPLICATE_TICK: 12, c: 1}))
                d = g.assess(_at(10, 0))
                self.assertFalse(d.healthy)
                self.assertEqual((d.reason_code, d.incident_kind), (REASON_FEED_UNHEALTHY, KIND_FEED_HEALTH))
                self.assertEqual(d.feed_state, HEALTH_DATA_QUALITY_DEGRADED)
                self.assertIn(f"{code}=1", d.detail)


def _reconciling(now: datetime, **overrides) -> dict:
    s = _summary(now, caught_up=False, pending_windows=2, in_flight_windows=1,
                 unresolved_gap_windows=2, unresolved_missing_bars=6)
    s.update(overrides)
    return s


class ReconciliationStatusTests(unittest.TestCase):
    def test_09_in_progress_run_is_reconciling_not_failure(self) -> None:
        now = _at(10, 0)
        report = _assessor().assess(as_of=now, collector_summary=_reconciling(now))
        rec = report.reconciliation_health
        self.assertEqual(rec.state, STATE_RECONCILING)
        self.assertTrue(rec.reconciling)
        self.assertFalse(rec.degraded)
        self.assertNotIn("reconciliation", report.degraded_subsystems)
        self.assertNotEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)

        # Still not eligible for PAPER entry while catching up.
        d = _Gate(_reconciling).assess(now)
        self.assertFalse(d.healthy)
        self.assertEqual(d.reason_code, REASON_RECONCILIATION_INCOMPLETE)

    def test_09b_reconciling_too_long_escalates_to_degraded(self) -> None:
        assessor = _assessor()
        t0 = _at(10, 0)
        self.assertEqual(assessor.assess(as_of=t0, collector_summary=_reconciling(t0)).reconciliation_health.state,
                         STATE_RECONCILING)
        t1 = t0 + timedelta(minutes=6)
        report = assessor.assess(as_of=t1, collector_summary=_reconciling(t1))
        self.assertEqual(report.reconciliation_health.state, STATE_DEGRADED)
        self.assertEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)
        self.assertIn("reconciliation_in_progress_too_long", report.reasons)

    def test_10_recovery_records_exactly_one_event(self) -> None:
        phase = {"s": "failed"}

        def summary(now):
            if phase["s"] == "failed":
                return _summary(now, caught_up=False, reconcile_healthy=False, failed_windows=1,
                                reconcile_errors=1, unresolved_gap_windows=1, unresolved_missing_bars=3)
            return _summary(now)

        g = _Gate(summary)
        g.assess(_at(10, 0))
        g.assess(_at(10, 1))
        phase["s"] = "healthy"
        for m in range(2, 6):
            g.assess(_at(10, m))
        types = [e.event_type for e in g.alerts.history]
        self.assertGreaterEqual(types.count(ALERT_DATA_RECONCILIATION_INCOMPLETE), 1)
        self.assertEqual(types.count(ALERT_DATA_RECONCILIATION_RECOVERED), 1)
        # The original warning stays in history, before the recovery.
        self.assertLess(types.index(ALERT_DATA_RECONCILIATION_INCOMPLETE),
                        types.index(ALERT_DATA_RECONCILIATION_RECOVERED))

    def test_10b_no_recovery_event_without_prior_warning(self) -> None:
        g = _Gate(_summary)
        for m in range(3):
            g.assess(_at(10, m))
        self.assertNotIn(ALERT_DATA_RECONCILIATION_RECOVERED, [e.event_type for e in g.alerts.history])

    def test_11_genuine_unresolved_gaps_remain_degraded(self) -> None:
        now = _at(10, 0)
        cases = {
            "exhausted": dict(exhausted_gap_windows=1, pending_windows=0, in_flight_windows=0),
            "retry": dict(retry_pending_windows=1),
            "failed": dict(failed_windows=1, reconcile_healthy=False, reconcile_errors=1),
            "idle_gap": dict(pending_windows=0, in_flight_windows=0),
        }
        for name, extra in cases.items():
            with self.subTest(case=name):
                report = _assessor().assess(as_of=now, collector_summary=_reconciling(now, **extra))
                self.assertEqual(report.reconciliation_health.state, STATE_DEGRADED)
                self.assertTrue(report.reconciliation_health.degraded)
                self.assertEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)


class DashboardStatusTests(unittest.TestCase):
    def _dashboard(self, summary: dict, now: datetime):
        from src.desktop_app.boundary import LocalDeskEngineBoundary

        with tempfile.TemporaryDirectory(prefix="m2fix_dash_") as td:
            root = Path(td)
            (root / "logs").mkdir()
            (root / "logs" / "nifty_collector_status.jsonl").write_text(
                json.dumps({"status": summary}) + "\n", encoding="utf-8"
            )
            boundary = LocalDeskEngineBoundary(project_root=root, calendar=_calendar(), now_fn=lambda: now,
                                               journal_path=root / "paper_session.sqlite")
            dash = boundary.read_dashboard()
            report = _assessor().assess(as_of=now, collector_summary=summary)
        return dash, report

    def test_12_global_status_agrees_with_quality_assessment(self) -> None:
        now = _at(10, 0)
        dup = _summary(now, rejected_ticks=7, duplicate_ticks=7, issue_counts={ISSUE_DUPLICATE_TICK: 7})
        dash, report = self._dashboard(dup, now)
        self.assertEqual(dash.feed_overall_state, HEALTH_HEALTHY)
        self.assertEqual(dash.feed_status_display, HEALTH_HEALTHY)
        self.assertEqual(dash.data_quality_detail, "OK (duplicate ticks ignored: 7)")
        self.assertEqual(dash.duplicate_ticks, 7)
        self.assertEqual(dash.feed_overall_state, report.overall_state)

        bad = _summary(now, rejected_ticks=8, duplicate_ticks=7,
                       issue_counts={ISSUE_DUPLICATE_TICK: 7, ISSUE_INVALID_TICK: 1})
        dash, report = self._dashboard(bad, now)
        self.assertEqual(dash.feed_overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertEqual(dash.feed_overall_state, report.overall_state)
        self.assertTrue(dash.feed_status_display.startswith("DATA_QUALITY_DEGRADED: invalid ticks detected"))
        self.assertEqual(dash.feed_status_display, dash.data_quality_detail)


class CandidateAndRiskMessagingTests(unittest.TestCase):
    def test_13_candidate_signals_explains_no_paper_session(self) -> None:
        from PySide6.QtWidgets import QApplication

        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from src.desktop_app.models import PaperCandidateItem
        from src.qorvex_ui.main_window import QorvexMainWindow
        from src.qorvex_ui.screens import NO_PAPER_SESSION_MESSAGE

        self.assertEqual(NO_PAPER_SESSION_MESSAGE, "No PAPER session running. Candidate generation is inactive.")
        blocked = PaperCandidateItem(trace_id="t1", status="BLOCKED", reason_code="CHAIN_UNAVAILABLE",
                                     selected_symbol="-", bias="BULLISH", sizing_reason="-",
                                     reason_detail="options chain snapshot unavailable")
        self.assertEqual(blocked.reason_display, "CHAIN_UNAVAILABLE: options chain snapshot unavailable")

        QApplication.instance() or QApplication(sys.argv)
        with tempfile.TemporaryDirectory(prefix="m2fix_ui_") as td:
            root = Path(td)
            jpath = root / "paper_session.sqlite"
            win = QorvexMainWindow(
                boundary=LocalDeskEngineBoundary(project_root=root, journal_path=jpath),
                journal_path=jpath, preferences_path=root / "prefs.json", project_root=root,
            )
            try:
                win.select_section("Trading Workspace")
                win.refresh()
                tw = win.trade_screen
                self.assertEqual(tw.lbl_cand_empty.text(), NO_PAPER_SESSION_MESSAGE)
                self.assertEqual(tw.cand_table.rowCount(), 0)
                # Test 14 (UI half): no session means runtime confirmation shows its genuine state.
                self.assertEqual(tw.tw_kpi_risk.sub.text(), "Runtime Risk Confirmation: NOT CONFIRMED")
                # Test 15 (UI half): options remain out of scope.
                self.assertIn("INDEX ONLY (NFO deferred)", tw.ctx_matrix._cells["Execution Scope"].text())
            finally:
                win.close()

    def test_14_runtime_confirmation_not_inferred_from_budget_check(self) -> None:
        from src.desk_ops.trade_decision_engine import evaluate_risk_constraints
        from src.qorvex_ui.screens import _risk_budget_label, _runtime_risk_label

        self.assertEqual(_risk_budget_label("APPROVED"), "Risk Budget Check: PASSED")
        self.assertEqual(_risk_budget_label("REJECTED"), "Risk Budget Check: FAILED")
        self.assertEqual(_risk_budget_label("UNAVAILABLE"), "Risk Budget Check: UNAVAILABLE")
        self.assertEqual(_runtime_risk_label(False), "Runtime Risk Confirmation: NOT CONFIRMED")
        self.assertEqual(_runtime_risk_label(None), "Runtime Risk Confirmation: UNKNOWN")
        self.assertNotIn("CONFIRM", _risk_budget_label("APPROVED"))

        missing = evaluate_risk_constraints(desk_config_path=Path(tempfile.gettempdir()) / "m2fix_no_cfg.json")
        self.assertNotEqual(missing.status, "APPROVED")
        self.assertNotIn("PASSED", missing.summary)


class SafetyBoundaryTests(unittest.TestCase):
    def test_15_nfo_access_restrictions_remain_enforced(self) -> None:
        from src.sector_intelligence import (
            PERM_BROKER_PERMISSION_PENDING,
            SectorDataUnavailableError,
            SectorIntelligenceStore,
            SectorResearchService,
        )

        with tempfile.TemporaryDirectory(prefix="m2fix_nfo_") as td:
            svc = SectorResearchService(SectorIntelligenceStore(Path(td) / "sector.sqlite"))
            perms = {p.source_id: p.permission_status for p in svc.get_source_permissions()}
            self.assertEqual(perms["KITE_NFO_SECTOR_DERIVATIVES"], PERM_BROKER_PERMISSION_PENDING)
            with self.assertRaises(SectorDataUnavailableError):
                svc.assert_source_authorised("KITE_NFO_SECTOR_DERIVATIVES")

    def test_16_nifty50_direct_registration_refused(self) -> None:
        from src.operational_risk.sizing import InstrumentSizingRegistry, TradableInstrumentSpec

        reg = InstrumentSizingRegistry()
        for sym in ("NSE:NIFTY 50", "NIFTY 50", "NIFTY50"):
            with self.subTest(symbol=sym), self.assertRaises(ValueError):
                reg.register(TradableInstrumentSpec(symbol=sym, lot_size=75))
        ev = reg.evaluate(symbol="NSE:NIFTY 50", direction="LONG", quantity=75, entry_price="24000",
                          stop_price="23950", estimated_costs=None)
        self.assertFalse(ev.is_valid)
        self.assertEqual(ev.reason_code, "UNSUPPORTED_INSTRUMENT")

    def test_execution_gates_unchanged(self) -> None:
        from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
