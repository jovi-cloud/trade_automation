"""Regression tests for the approved health-reporting correction.

Covers: missing reconciliation and persistence fields, session-expiry propagation through the
snapshot (including the old nested-key lookup), unresolved gaps, capacity exhaustion, collector
evidence age as an owner setting, UNKNOWN admission blocking, open-position monitoring under a
blocked gate, and healthy recovery after fresh valid evidence.

Synthetic and in-memory only. No database, Kite, collector process, or broker.
"""

import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from src.desk_ops import runtime as rtm
from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.health import CRITICAL, DEGRADED, HEALTHY, UNKNOWN, collector_view_for, reconciliation_view
from src.integrations.kite.feed_health import (
    HEALTH_HEALTHY,
    HEALTH_RECONCILIATION_DEGRADED,
    STATE_DEGRADED,
    STATE_DISABLED,
    STATE_HEALTHY,
    STATE_UNKNOWN,
    FeedHealthConfig,
    OperationalFeedHealthMonitor,
)
from src.monitoring.health import OperationalFeedMonitor
from src.options_paper.service import ManualStop
from tests.test_desk_ops import CE, NOW, CollectorFile, ReconSource, _runtime, collector_status
from tests.test_feed_health_monitoring import (
    _build_test_calendar,
    _healthy_persistence_status,
    _healthy_reconcile_status,
    _StubPersistenceWorker,
    _StubReconciler,
)

IST = ZoneInfo("Asia/Kolkata")
MARKET_TIME = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
CLOSED_TIME = datetime(2030, 1, 4, 20, 0, tzinfo=IST)

RECON_FIELDS = (
    "reconcile_healthy", "session_expired", "capacity_exhausted", "pending_windows", "retry_pending_windows",
    "failed_windows", "reconcile_errors", "historical_api_calls_failed", "caught_up",
    "unresolved_gap_windows", "unresolved_missing_bars", "exhausted_gap_windows", "calendar_coverage_unknown",
)
PERSISTENCE_FIELDS = ("persistence_healthy", "capacity_exhausted", "overflow_events", "unpersisted_candles",
                      "persisted_candles")


def _summary(**overrides):
    """A complete collector summary as live_feed.status_summary() writes it (top-level keys)."""
    base = dict(
        reconciliation_enabled=True, reconcile_healthy=True, session_expired=False, capacity_exhausted=False,
        pending_windows=0, retry_pending_windows=0, in_flight_windows=0, failed_windows=0, reconcile_errors=0,
        historical_api_calls_failed=0, caught_up=True, unresolved_gap_windows=0, unresolved_missing_bars=0,
        exhausted_gap_windows=0, calendar_coverage_unknown=False,
        persistence_enabled=True, persistence_healthy=True, unpersisted_candles=0,
        persisted_candles=10, overflow_events=0, last_persistence_error=None,
    )
    base.update(overrides)
    return base


def _without(keys, base=None):
    data = dict(base if base is not None else _summary())
    for key in keys:
        data.pop(key)
    return data


def _assess(summary=None, reconciler=None, persistence_worker=None, now=MARKET_TIME):
    calendar = _build_test_calendar()
    assessor = OperationalFeedHealthMonitor(calendar, config=FeedHealthConfig(
        stale_after=timedelta(seconds=15), candle_completion_grace=timedelta(seconds=5)))
    return assessor.assess(as_of=now, collector_summary=summary, reconciler=reconciler,
                           persistence_worker=persistence_worker)


class MissingEvidenceTests(unittest.TestCase):
    def test_missing_reconciliation_field_is_unknown_not_healthy(self):
        report = _assess(_without(["session_expired"]))
        rec = report.reconciliation_health
        self.assertEqual(rec.state, STATE_UNKNOWN)
        self.assertFalse(rec.healthy)
        self.assertTrue(rec.degraded)
        self.assertIsNone(rec.session_expired)
        self.assertIn("reconciliation_status_unavailable", report.reasons)
        self.assertNotEqual(report.overall_state, HEALTH_HEALTHY)

    def test_missing_reconciliation_enabled_key_is_unknown_not_disabled(self):
        report = _assess(_without(["reconciliation_enabled"]))
        self.assertEqual(report.reconciliation_health.state, STATE_UNKNOWN)
        self.assertIsNone(report.reconciliation_health.caught_up)

    def test_explicitly_disabled_reconciliation_is_disabled_not_unknown_and_not_degraded(self):
        report = _assess(_summary(reconciliation_enabled=False))
        rec = report.reconciliation_health
        self.assertEqual(rec.state, STATE_DISABLED)
        self.assertFalse(rec.enabled)
        self.assertFalse(rec.degraded)
        self.assertIsNone(rec.failed_windows)  # counters are not invented for a disabled source

    def test_reconciler_object_missing_a_field_is_unknown(self):
        partial = SimpleNamespace(reconcile_healthy=True, session_expired=False, caught_up=True)
        report = _assess(reconciler=SimpleNamespace(status=lambda: partial))
        self.assertEqual(report.reconciliation_health.state, STATE_UNKNOWN)

    def test_reconciler_status_error_is_unknown(self):
        def boom():
            raise RuntimeError("status unreadable")

        report = _assess(reconciler=SimpleNamespace(status=boom))
        self.assertEqual(report.reconciliation_health.state, STATE_UNKNOWN)
        self.assertFalse(report.reconciliation_health.healthy)

    def test_missing_persistence_field_is_unknown_with_unknown_counters(self):
        report = _assess(_without(["persistence_healthy"]))
        p = report.persistence_health
        self.assertEqual(p.state, STATE_UNKNOWN)
        self.assertTrue(p.degraded)
        self.assertIsNone(p.queue_depth)
        self.assertIsNone(p.unpersisted_candles)
        self.assertIn("persistence_status_unavailable", report.reasons)

    def test_missing_persistence_enabled_key_is_unknown(self):
        self.assertEqual(_assess(_without(["persistence_enabled"])).persistence_health.state, STATE_UNKNOWN)

    def test_explicitly_disabled_persistence_is_disabled(self):
        p = _assess(_summary(persistence_enabled=False)).persistence_health
        self.assertEqual(p.state, STATE_DISABLED)
        self.assertFalse(p.degraded)
        self.assertIsNone(p.unpersisted_candles)

    def test_persistence_errors_are_not_fabricated_from_the_health_flag(self):
        p = _assess(_summary(persistence_healthy=False, unpersisted_candles=2)).persistence_health
        self.assertIsNone(p.persistence_errors)  # the old code set this to 1 for any unhealthy summary
        self.assertEqual(p.state, STATE_DEGRADED)

    def test_worker_missing_a_counter_is_unknown_not_zero(self):
        status = _healthy_persistence_status()
        status = SimpleNamespace(**{**status.__dict__, "queued_candles": None})
        report = _assess(persistence_worker=SimpleNamespace(status=lambda: status))
        self.assertEqual(report.persistence_health.state, STATE_UNKNOWN)

    def test_complete_evidence_is_healthy(self):
        report = _assess(_summary())
        self.assertEqual(report.reconciliation_health.state, STATE_HEALTHY)
        self.assertEqual(report.persistence_health.state, STATE_HEALTHY)
        self.assertFalse(report.reconciliation_health.degraded)
        self.assertFalse(report.persistence_health.degraded)

    def test_every_missing_required_field_is_unknown_never_healthy(self):
        for field in RECON_FIELDS:
            with self.subTest(reconciliation_field=field):
                state = _assess(_without([field])).reconciliation_health.state
                self.assertEqual(state, STATE_UNKNOWN)
        for field in PERSISTENCE_FIELDS:
            with self.subTest(persistence_field=field):
                state = _assess(_without([field])).persistence_health.state
                self.assertEqual(state, STATE_UNKNOWN)

    def test_inconsistent_evidence_is_never_reported_healthy(self):
        cases = [
            _summary(reconcile_healthy=True, failed_windows=3),
            _summary(reconcile_healthy=True, session_expired=True),
            _summary(reconcile_healthy=True, unresolved_missing_bars=5),
            _summary(reconcile_healthy=True, capacity_exhausted=True),
        ]
        for case in cases:
            with self.subTest(case={k: case[k] for k in ("failed_windows", "session_expired",
                                                          "unresolved_missing_bars", "capacity_exhausted")}):
                self.assertTrue(_assess(case).reconciliation_health.degraded)


class PropagationTests(unittest.TestCase):
    def test_session_expiry_propagates_as_degraded_with_reason(self):
        # Outside market hours, so reconciliation is the top-level state (no tick feed in this test).
        report = _assess(_summary(session_expired=True, reconcile_healthy=False, caught_up=False),
                         now=CLOSED_TIME)
        self.assertTrue(report.reconciliation_health.session_expired)
        self.assertIn("kite_session_expired", report.reasons)
        self.assertEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)

    def test_unresolved_gaps_propagate(self):
        report = _assess(_summary(unresolved_missing_bars=4, unresolved_gap_windows=1))
        rec = report.reconciliation_health
        self.assertEqual(rec.unresolved_missing_bars, 4)
        self.assertTrue(rec.degraded)
        self.assertIn("reconciliation_unresolved_gaps", report.reasons)

    def test_exhausted_gap_windows_propagate(self):
        report = _assess(_summary(exhausted_gap_windows=2, unresolved_missing_bars=7, unresolved_gap_windows=2))
        self.assertEqual(report.reconciliation_health.exhausted_gap_windows, 2)
        self.assertIn("reconciliation_unresolved_gaps", report.reasons)

    def test_capacity_exhaustion_propagates(self):
        report = _assess(_summary(capacity_exhausted=True))
        self.assertTrue(report.reconciliation_health.capacity_exhausted)
        self.assertIn("reconciliation_capacity_exhausted", report.reasons)

    def test_failed_windows_propagate(self):
        report = _assess(_summary(failed_windows=2, reconcile_healthy=False, caught_up=False))
        self.assertEqual(report.reconciliation_health.failed_windows, 2)
        self.assertIn("reconciliation_failed_windows", report.reasons)


class SnapshotMappingTests(unittest.TestCase):
    """src/monitoring/health.py must read the real top-level keys, never a nested mapping."""

    def _snapshot(self, summary, now=MARKET_TIME, alive=True):
        monitor = OperationalFeedMonitor(calendar=_build_test_calendar())
        return monitor.assess(collector_summary=summary, collector_alive=alive, now=now)

    def test_session_expiry_is_true_when_the_top_level_key_says_so(self):
        snap = self._snapshot(_summary(session_expired=True))
        self.assertIs(snap.reconciliation_session_expired, True)
        self.assertFalse(snap.is_operational_healthy)
        self.assertIn("Kite authentication session is invalid or expired", snap.reasons)

    def test_nested_reconciliation_mapping_cannot_mask_session_expiry(self):
        # A nested mapping that says the opposite must be ignored: the collector never writes one.
        summary = _summary(session_expired=True, reconciliation={"session_expired": False, "caught_up": True})
        snap = self._snapshot(summary)
        self.assertIs(snap.reconciliation_session_expired, True)
        self.assertFalse(snap.is_operational_healthy)

    def test_session_expiry_blocks_operational_health_outside_market_hours_too(self):
        snap = self._snapshot(_summary(session_expired=True), now=CLOSED_TIME)
        self.assertIs(snap.reconciliation_session_expired, True)
        self.assertFalse(snap.is_operational_healthy)

    def test_snapshot_exposes_unresolved_gaps_failed_windows_and_capacity(self):
        snap = self._snapshot(_summary(unresolved_missing_bars=3, exhausted_gap_windows=1, failed_windows=2,
                                       capacity_exhausted=True))
        self.assertEqual(snap.reconciliation_unresolved_missing_bars, 3)
        self.assertEqual(snap.reconciliation_exhausted_gap_windows, 1)
        self.assertEqual(snap.reconciliation_failed_windows, 2)
        self.assertIs(snap.reconciliation_capacity_exhausted, True)
        self.assertFalse(snap.is_operational_healthy)

    def test_missing_reconciliation_evidence_is_unknown_in_the_snapshot(self):
        snap = self._snapshot(_without(["session_expired"]))
        self.assertEqual(snap.reconciliation_state, STATE_UNKNOWN)
        self.assertIsNone(snap.reconciliation_session_expired)
        self.assertFalse(snap.is_operational_healthy)
        self.assertIn("reconciliation status unavailable", snap.reasons)

    def test_unknown_reconciliation_blocks_operational_health_outside_market_hours(self):
        snap = self._snapshot(_without(["caught_up"]), now=CLOSED_TIME)
        self.assertFalse(snap.is_operational_healthy)

    def test_complete_healthy_reconciliation_is_reported_as_not_expired(self):
        snap = self._snapshot(_summary())
        self.assertIs(snap.reconciliation_session_expired, False)
        self.assertEqual(snap.reconciliation_state, STATE_HEALTHY)


class CollectorEvidenceAgeTests(unittest.TestCase):
    def test_collector_evidence_age_has_no_default(self):
        self.assertIn("max_collector_evidence_age_seconds",
                      DeskConfig().missing_owner_parameters())

    def test_missing_evidence_age_is_unknown_and_blocks_admission(self):
        rt = _runtime(config=DeskConfig(**{**synthetic_test_config().__dict__,
                                           "max_collector_evidence_age_seconds": None}))
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        gate = [c for c in rt.startup_checks if c.name == "collector"][-1]
        self.assertEqual(gate.detail, UNKNOWN)
        self.assertIsNone(rt.ledger.open)

    def test_unbounded_evidence_is_unknown_with_a_named_warning(self):
        c = CollectorFile()
        c.append("status", collector_status(), NOW)
        view = collector_view_for(c.source, NOW, max_age_seconds=None)
        self.assertEqual(view.state, UNKNOWN)
        self.assertEqual(view.evidence, "UNBOUNDED")
        self.assertIn("COLLECTOR_FRESHNESS_UNCONFIGURED", [a.code for a in view.alerts])

    def test_invalid_evidence_age_values_are_rejected(self):
        for bad in (0, -5, True, 1.5, "120"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                DeskConfig(**{**synthetic_test_config().__dict__, "max_collector_evidence_age_seconds": bad})

    def test_stale_evidence_is_unknown_never_healthy(self):
        c = CollectorFile()
        c.append("status", collector_status(), NOW)
        view = collector_view_for(c.source, NOW + timedelta(minutes=10), max_age_seconds=120)
        self.assertEqual(view.evidence, "STALE")
        self.assertEqual(view.state, UNKNOWN)
        self.assertNotEqual(view.state, HEALTHY)

    def test_stale_evidence_blocks_admission_at_evaluation_time(self):
        c = CollectorFile()
        c.append("status", collector_status(), NOW)
        rt = _runtime(collector=c)
        rt.start(NOW)
        self.assertEqual(rt.state, rtm.TRADING)
        late = NOW + timedelta(minutes=10)
        trace = rt.evaluate(now=late, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, rtm.BLOCK_HEALTH)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.state, rtm.MONITOR_ONLY)


class AdmissionPolicyTests(unittest.TestCase):
    def test_healthy_gates_admit(self):
        rt = _runtime()
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")

    def test_unknown_reconciliation_blocks_new_admission_after_start(self):
        source = ReconSource()
        rt = _runtime(reconciliation=source)
        self.assertEqual(rt.start(NOW), rtm.TRADING)
        source.error = RuntimeError("status unreadable")
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.status, "BLOCKED")
        self.assertEqual(trace.reason_code, rtm.BLOCK_HEALTH)
        self.assertIn("reconciliation UNKNOWN", trace.reason_detail)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.state, rtm.MONITOR_ONLY)

    def test_critical_reconciliation_blocks_new_admission_after_start(self):
        source = ReconSource()
        rt = _runtime(reconciliation=source)
        rt.start(NOW)
        source.set(session_expired=True, caught_up=False)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, rtm.BLOCK_HEALTH)
        self.assertIn("reconciliation CRITICAL", trace.reason_detail)
        self.assertIsNone(rt.ledger.open)

    def test_degraded_reconciliation_blocks_admission(self):
        # M2 admission safety closure: DEGRADED reconciliation (parked windows, not caught up)
        # no longer admits. It is shown on the dashboard and the desk stays MONITOR_ONLY.
        rt = _runtime(reconciliation=ReconSource(failed_windows=1, caught_up=False))
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.status, "BLOCKED")
        self.assertEqual(trace.reason_code, rtm.BLOCK_NOT_TRADING)
        self.assertIsNone(rt.ledger.open)

    def test_open_position_is_still_monitored_when_the_gate_becomes_unknown(self):
        source = ReconSource()
        rt = _runtime(reconciliation=source)
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")
        source.error = RuntimeError("status unreadable")
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).reason_code, rtm.BLOCK_HEALTH)
        self.assertIsNotNone(rt.ledger.open)  # not closed or discarded by the gate
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=1))
        self.assertIsNotNone(exit_result)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")
        self.assertIsNone(rt.ledger.open)

    def test_healthy_recovery_after_fresh_valid_evidence_restores_admission(self):
        source = ReconSource()
        c = CollectorFile()
        c.append("status", collector_status(persistence_healthy=False), NOW)
        rt = _runtime(reconciliation=source, collector=c)
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).reason_code, rtm.BLOCK_NOT_TRADING)

        c.append("status", collector_status(), NOW)  # fresh, valid, dated at the same instant as the data
        source.error = None
        self.assertEqual(rt.recover(NOW), rtm.TRADING)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")

    def test_reconciliation_recovers_from_unknown_to_healthy(self):
        source = ReconSource()
        source.error = RuntimeError("status unreadable")
        self.assertEqual(reconciliation_view(source).state, UNKNOWN)
        source.error = None
        self.assertEqual(reconciliation_view(source).state, HEALTHY)
        source.set(failed_windows=1, caught_up=False)
        self.assertEqual(reconciliation_view(source).state, DEGRADED)


def _stop():
    return ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, CE.symbol)


if __name__ == "__main__":
    unittest.main()
