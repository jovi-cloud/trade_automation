"""M2 live data health and PAPER admission safety closure.

Covers the shared feed-health contract, verified recovery, the engine feed gate, the collector
reconciliation adapter that replaced the fixed caught_up=True stub, supervisor/engine agreement,
the live PAPER application, the desktop boundaries and the System & Monitoring presentation.

Synthetic only: temp files, in-memory journals, scripted sources. No database, Kite, collector
process, supervisor, engine service or broker.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import os
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.desk_ops import runtime as rtm
from src.desk_ops.feed_health_gate import CollectorFeedHealthSource
from src.desk_ops.health import HEALTHY, UNKNOWN, CollectorStatusSource, reconciliation_view
from src.desk_ops.live_paper_provider import (
    CollectorRecordReconciliation,
    LivePaperComposeContext,
    LivePaperComposeError,
    _default_build_reconciliation,
    production_live_paper_factories,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.integrations.kite.feed_health import OperationalFeedHealthMonitor
from src.market_data.calendar import (
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.market_data.session import IST
from src.monitoring import feed_admission as fa
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.paper_trading.feed_gate import REASON_RECONCILIATION_INCOMPLETE
from src.options_paper.service import ManualStop
from tests import isolation
from tests.test_desk_ops import CE, NOW, CollectorFile, ReconSource, _runtime, collector_status

DAY = date(2030, 1, 4)
MAX_AGE = 60


def setUpModule() -> None:
    isolation.install()


def _at(hh: int, mm: int = 0, ss: int = 0) -> datetime:
    return datetime(DAY.year, DAY.month, DAY.day, hh, mm, ss, tzinfo=IST)


def _calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(CalendarEntry(trading_date=DAY, session_type=SESSION_TYPE_REGULAR,
                               open_time=datetime.min.time().replace(hour=9, minute=15),
                               close_time=datetime.min.time().replace(hour=15, minute=30),
                               source="m2 admission test", verification_status=VERIFICATION_VERIFIED),),
        verified_date_ranges=((DAY, DAY),),
    )


def _summary(now: datetime, **overrides) -> dict:
    """Collector status_summary() shape for a fresh, fully healthy feed at `now`."""
    s = {
        "connection_state": "CONNECTED", "connected": True,
        "last_tick_at": (now - timedelta(seconds=2)).isoformat(),
        "accepted_ticks": 120, "rejected_ticks": 0, "duplicate_ticks": 0, "issue_counts": {},
        "late_ticks": 0, "dropped_ticks": 0, "disconnect_count": 0, "reconnect_attempts": 0,
        "stale_feed_events": 0,
        "latest_1m_timestamp": (now.replace(second=0, microsecond=0) - timedelta(minutes=1)).isoformat(),
        "latest_5m_timestamp": (now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
                                - timedelta(minutes=5)).isoformat(),
        "persistence_enabled": True, "persistence_healthy": True, "unpersisted_candles": 0,
        "persisted_candles": 10, "overflow_events": 0, "capacity_exhausted": False,
        "last_persistence_error": None,
        "reconciliation_enabled": True, "reconcile_healthy": True, "session_expired": False,
        "caught_up": True, "pending_windows": 0, "retry_pending_windows": 0, "in_flight_windows": 0,
        "failed_windows": 0, "reconcile_errors": 0, "historical_api_calls_failed": 0,
        "unresolved_gap_windows": 0, "unresolved_missing_bars": 0, "exhausted_gap_windows": 0,
        "calendar_coverage_unknown": False,
    }
    s.update(overrides)
    return s


RECONCILING = dict(pending_windows=1, in_flight_windows=1, caught_up=False,
                   unresolved_gap_windows=1, unresolved_missing_bars=3, reconcile_healthy=False)
DISCONNECTED = dict(connection_state="DISCONNECTED", connected=False)


def _monitor() -> OperationalFeedHealthMonitor:
    return OperationalFeedHealthMonitor(
        _calendar(), config=OperationalHealthThresholds().to_feed_health_config())


def _classify(summary: dict | None, now: datetime, *, alive=True, fresh=True, monitor=None):
    report = None if summary is None else (monitor or _monitor()).assess(
        symbol="NIFTY", as_of=now, collector_summary=summary)
    return fa.classify_feed_health(fa.evidence_from_report(
        report, collector_alive=alive, evidence_fresh=fresh, evidence_age_seconds=1.0))


def _assessment(state: str, code: str = "TEST") -> fa.FeedHealthAssessment:
    return fa.FeedHealthAssessment(state=state, admissible=state == fa.FEED_HEALTHY,
                                   reason_code=code, detail=f"scripted {state}")


class ContractClassificationTests(unittest.TestCase):
    def test_healthy_feed_is_admissible(self):
        a = _classify(_summary(_at(10)), _at(10))
        self.assertEqual((a.state, a.admissible, a.reason_code), (fa.FEED_HEALTHY, True, fa.REASON_HEALTHY))

    def test_reconciling_is_not_healthy_even_when_m2_overall_reads_healthy(self):
        now = _at(10)
        report = _monitor().assess(symbol="NIFTY", as_of=now, collector_summary=_summary(now, **RECONCILING))
        self.assertEqual(report.reconciliation_health.state, "RECONCILING")
        a = fa.classify_feed_health(fa.evidence_from_report(report, collector_alive=True, evidence_fresh=True))
        self.assertEqual(a.state, fa.FEED_RECONCILING)
        self.assertFalse(a.admissible)
        self.assertEqual(a.reason_code, fa.REASON_RECONCILIATION_IN_PROGRESS)

    def test_reconciling_beyond_allowed_duration_is_degraded(self):
        monitor = _monitor()
        _classify(_summary(_at(10), **RECONCILING), _at(10), monitor=monitor)
        later = _at(10, 6)
        a = _classify(_summary(later, **RECONCILING), later, monitor=monitor)
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DEGRADED, fa.REASON_RECONCILIATION_OVERDUE))

    def test_failed_reconciliation_is_degraded(self):
        a = _classify(_summary(_at(10), failed_windows=1, caught_up=False), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DEGRADED, fa.REASON_RECONCILIATION_DEGRADED))

    def test_not_caught_up_with_healthy_reconciliation_counters_is_reconciling(self):
        a = _classify(_summary(_at(10), caught_up=False), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_RECONCILING, fa.REASON_RECONCILIATION_NOT_CAUGHT_UP))

    def test_disabled_reconciliation_cannot_confirm_completeness(self):
        a = _classify(_summary(_at(10), reconciliation_enabled=False), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DEGRADED, fa.REASON_RECONCILIATION_DISABLED))

    def test_websocket_disconnected(self):
        a = _classify(_summary(_at(10), **DISCONNECTED), _at(10))
        self.assertEqual(a.state, fa.FEED_DISCONNECTED)

    def test_stale_ticks_are_degraded(self):
        now = _at(10)
        a = _classify(_summary(now, last_tick_at=(now - timedelta(seconds=60)).isoformat()), now)
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DEGRADED, fa.REASON_FEED_STALE))

    def test_missing_tick_timestamp_is_never_healthy(self):
        a = _classify(_summary(_at(10), last_tick_at=None), _at(10))
        self.assertNotEqual(a.state, fa.FEED_HEALTHY)
        self.assertFalse(a.admissible)

    def test_persistence_worker_failure_is_degraded_not_healthy(self):
        a = _classify(_summary(_at(10), persistence_healthy=False), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DEGRADED, fa.REASON_PERSISTENCE_DEGRADED))

    def test_duplicate_ticks_alone_do_not_degrade(self):
        a = _classify(_summary(_at(10), rejected_ticks=7, duplicate_ticks=7,
                               issue_counts={"duplicate_tick": 7}), _at(10))
        self.assertEqual(a.state, fa.FEED_HEALTHY)

    def test_session_expired_blocks(self):
        a = _classify(_summary(_at(10), session_expired=True), _at(10))
        self.assertFalse(a.admissible)
        self.assertEqual(a.state, fa.FEED_DEGRADED)

    def test_market_closed_is_not_admissible(self):
        a = _classify(_summary(_at(20)), _at(20))
        self.assertEqual(a.state, fa.FEED_MARKET_CLOSED)
        self.assertFalse(a.admissible)

    def test_unverified_calendar_date_is_unknown(self):
        later = datetime(2031, 6, 2, 10, 0, tzinfo=IST)
        a = _classify(_summary(later), later)
        self.assertEqual(a.state, fa.FEED_UNKNOWN)

    def test_missing_stale_and_unverifiable_evidence_fail_closed(self):
        now = _at(10)
        cases = {
            "missing": (_classify(None, now), fa.FEED_UNKNOWN, fa.REASON_EVIDENCE_MISSING),
            "freshness unknown": (_classify(_summary(now), now, fresh=None), fa.FEED_UNKNOWN,
                                  fa.REASON_EVIDENCE_FRESHNESS_UNKNOWN),
            "stale": (_classify(_summary(now), now, fresh=False), fa.FEED_UNKNOWN, fa.REASON_EVIDENCE_STALE),
            "liveness unknown": (_classify(_summary(now), now, alive=None), fa.FEED_UNKNOWN,
                                 fa.REASON_COLLECTOR_LIVENESS_UNKNOWN),
            "collector down": (_classify(_summary(now), now, alive=False), fa.FEED_DISCONNECTED,
                               fa.REASON_COLLECTOR_DOWN),
            "no evidence object": (fa.classify_feed_health(None), fa.FEED_UNKNOWN, fa.REASON_EVIDENCE_MISSING),
        }
        for name, (a, state, code) in cases.items():
            with self.subTest(name):
                self.assertEqual((a.state, a.reason_code), (state, code))
                self.assertFalse(a.admissible)

    def test_only_healthy_is_ever_admissible(self):
        for state in fa.FEED_STATES:
            ev = fa.FeedHealthEvidence(
                assessed_at=_at(10), overall_state="HEALTHY", reconciliation_state="HEALTHY",
                reconciliation_caught_up=True, collector_alive=True, evidence_fresh=True)
            healthy = fa.classify_feed_health(ev)
            self.assertTrue(healthy.admissible)
            forged = fa.assessment_from_mapping({**healthy.to_dict(), "state": state})
            self.assertEqual(forged.admissible, state == fa.FEED_HEALTHY, state)

    def test_ipc_mapping_never_defaults_to_healthy(self):
        for payload in (None, {}, {"state": "GREEN", "reason_code": "X"}, "HEALTHY",
                        {"state": "HEALTHY", "reason_code": "FEED_HEALTHY"}):
            with self.subTest(payload=payload):
                self.assertFalse(fa.assessment_from_mapping(payload).admissible)


class RecoveryGuardTests(unittest.TestCase):
    def setUp(self):
        self.ok = _assessment(fa.FEED_HEALTHY, fa.REASON_HEALTHY)

    def test_start_requires_two_distinct_fresh_observations(self):
        guard = fa.FeedAdmissionGuard()
        first = guard.evaluate(self.ok, evidence_token=1)
        self.assertFalse(first.admissible)
        self.assertEqual((first.state, first.reason_code, first.recovery),
                         (fa.FEED_HEALTHY, fa.REASON_RECOVERY_UNCONFIRMED, fa.RECOVERY_CONFIRMING))
        self.assertIn("1/2", first.detail)
        self.assertFalse(guard.evaluate(self.ok, evidence_token=1).admissible, "same evidence counted twice")
        self.assertTrue(guard.evaluate(self.ok, evidence_token=2).admissible)

    def test_unhealthy_observation_resets_and_recovery_is_reported_once_confirmed(self):
        guard = fa.FeedAdmissionGuard()
        guard.evaluate(self.ok, evidence_token=1)
        guard.evaluate(self.ok, evidence_token=2)
        blocked = guard.evaluate(_assessment(fa.FEED_RECONCILING), evidence_token=3)
        self.assertFalse(blocked.admissible)
        self.assertFalse(guard.evaluate(self.ok, evidence_token=3).admissible, "pre-recovery evidence reused")
        self.assertFalse(guard.evaluate(self.ok, evidence_token=4).admissible)
        confirmed = guard.evaluate(self.ok, evidence_token=5)
        self.assertTrue(confirmed.admissible)
        self.assertEqual(confirmed.recovery, fa.RECOVERY_CONFIRMED)

    def test_undated_healthy_assessment_is_not_admitted(self):
        guard = fa.FeedAdmissionGuard(required_observations=1)
        self.assertFalse(guard.evaluate(self.ok, evidence_token=None).admissible)

    def test_older_evidence_never_counts(self):
        guard = fa.FeedAdmissionGuard()
        guard.evaluate(self.ok, evidence_token=5)
        self.assertFalse(guard.evaluate(self.ok, evidence_token=4).admissible)


class _StatusLog:
    """A collector status JSONL file read through the real CollectorStatusSource + engine feed source."""

    def __init__(self, *, alive=True, preexisting: dict | None = None):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "nifty_collector_status.jsonl"
        if preexisting is not None:
            self.path.write_text(json.dumps({"event": "status", "status": preexisting}) + "\n", encoding="utf-8")
        self.alive = alive
        self.source = CollectorStatusSource(
            status_log_path=self.path,
            process_alive=None if alive is None else (lambda: self.alive))
        self.feed = CollectorFeedHealthSource(self.source, calendar=_calendar())
        self.baseline = self.assess(_at(9, 59))  # the engine starts watching before new records

    def close(self):
        self._dir.cleanup()

    def write(self, summary: dict, at: datetime, event: str = "status") -> fa.FeedHealthAssessment:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"event": event, "status": summary}) + "\n")
        return self.assess(at)

    def assess(self, at: datetime) -> fa.FeedHealthAssessment:
        return self.feed.assess(at, max_evidence_age_seconds=MAX_AGE)

    def confirm_healthy(self, at: datetime) -> datetime:
        self.write(_summary(at), at)
        nxt = at + timedelta(seconds=5)
        result = self.write(_summary(nxt), nxt)
        assert result.admissible, result
        return nxt


class EngineFeedSourceTests(unittest.TestCase):
    def setUp(self):
        self.logs: list[_StatusLog] = []

    def tearDown(self):
        for log in self.logs:
            log.close()

    def _log(self, **kw) -> _StatusLog:
        log = _StatusLog(**kw)
        self.logs.append(log)
        return log

    def test_restart_cannot_reuse_records_written_before_the_engine_looked(self):
        log = self._log(preexisting=_summary(_at(10)))
        for a in (log.baseline, log.assess(_at(10))):
            self.assertEqual((a.state, a.reason_code), (fa.FEED_UNKNOWN, fa.REASON_EVIDENCE_MISSING))

    def test_fresh_healthy_evidence_admits_only_after_confirmation(self):
        log = self._log()
        first = log.write(_summary(_at(10)), _at(10))
        self.assertEqual((first.state, first.admissible, first.recovery),
                         (fa.FEED_HEALTHY, False, fa.RECOVERY_CONFIRMING))
        second = log.write(_summary(_at(10, 0, 5)), _at(10, 0, 5))
        self.assertTrue(second.admissible)

    def test_stale_evidence_is_unknown(self):
        log = self._log()
        t = log.confirm_healthy(_at(10))
        stale = log.assess(t + timedelta(seconds=MAX_AGE + 30))
        self.assertEqual((stale.state, stale.reason_code), (fa.FEED_UNKNOWN, fa.REASON_EVIDENCE_STALE))

    def test_collector_exit_and_process_down_are_disconnected(self):
        log = self._log()
        t = log.confirm_healthy(_at(10))
        exited = log.write(_summary(t), t + timedelta(seconds=1), event="final_status")
        self.assertEqual((exited.state, exited.reason_code), (fa.FEED_DISCONNECTED, fa.REASON_COLLECTOR_DOWN))
        down = self._log()
        down.confirm_healthy(_at(10))
        down.alive = False
        a = down.assess(_at(10, 0, 6))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_DISCONNECTED, fa.REASON_COLLECTOR_DOWN))

    def test_unknown_process_liveness_is_unknown(self):
        log = self._log(alive=None)
        a = log.write(_summary(_at(10)), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_UNKNOWN, fa.REASON_COLLECTOR_LIVENESS_UNKNOWN))

    def test_assessment_failure_is_unknown_never_healthy(self):
        log = self._log()

        def boom(**_):
            raise RuntimeError("monitor failed")

        log.feed = CollectorFeedHealthSource(log.source, calendar=_calendar(),
                                             monitor=SimpleNamespace(assess=boom))
        log.assess(_at(9, 59))
        a = log.write(_summary(_at(10)), _at(10))
        self.assertEqual((a.state, a.reason_code), (fa.FEED_UNKNOWN, fa.REASON_ASSESSMENT_FAILED))

    def test_lifecycle_healthy_reconciling_healthy(self):
        log = self._log()
        t = log.confirm_healthy(_at(10))
        t += timedelta(seconds=5)
        self.assertEqual(log.write(_summary(t, **RECONCILING), t).state, fa.FEED_RECONCILING)
        t += timedelta(seconds=5)
        confirming = log.write(_summary(t), t)
        self.assertFalse(confirming.admissible, "one healthy record is not verified recovery")
        t += timedelta(seconds=5)
        recovered = log.write(_summary(t), t)
        self.assertTrue(recovered.admissible)
        self.assertEqual(recovered.recovery, fa.RECOVERY_CONFIRMED)

    def test_lifecycle_healthy_reconciling_degraded(self):
        log = self._log()
        t = log.confirm_healthy(_at(10))
        t += timedelta(seconds=5)
        self.assertEqual(log.write(_summary(t, **RECONCILING), t).state, fa.FEED_RECONCILING)
        t += timedelta(minutes=6)
        overdue = log.write(_summary(t, **RECONCILING), t)
        self.assertEqual((overdue.state, overdue.reason_code), (fa.FEED_DEGRADED, fa.REASON_RECONCILIATION_OVERDUE))

    def test_lifecycle_healthy_disconnected_reconciling_healthy(self):
        log = self._log()
        t = log.confirm_healthy(_at(10))
        states = []
        for overrides in (DISCONNECTED, RECONCILING, {}, {}):
            t += timedelta(seconds=5)
            a = log.write(_summary(t, **overrides), t)
            states.append((a.state, a.admissible))
        self.assertEqual(states, [(fa.FEED_DISCONNECTED, False), (fa.FEED_RECONCILING, False),
                                  (fa.FEED_HEALTHY, False), (fa.FEED_HEALTHY, True)])


class _ScriptedFeed:
    def __init__(self, assessment):
        self.assessment = assessment
        self.calls = 0

    def assess(self, now, *, max_evidence_age_seconds):
        self.calls += 1
        if isinstance(self.assessment, Exception):
            raise self.assessment
        return self.assessment


def _stop():
    return ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, CE.symbol)


class RuntimeFeedGateTests(unittest.TestCase):
    def _rt(self, state=fa.FEED_HEALTHY, **kw):
        rt = _runtime(**kw)
        rt.feed_health = _ScriptedFeed(_assessment(state))
        return rt

    def test_healthy_feed_admits(self):
        rt = self._rt()
        self.assertEqual(rt.start(NOW), rtm.TRADING)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")

    def test_every_unhealthy_state_blocks_admission_at_start_with_an_explicit_reason(self):
        for state in (fa.FEED_RECONCILING, fa.FEED_DEGRADED, fa.FEED_DISCONNECTED, fa.FEED_UNKNOWN,
                      fa.FEED_MARKET_CLOSED):
            with self.subTest(state=state):
                rt = self._rt(state)
                self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
                trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
                self.assertEqual(trace.status, "BLOCKED")
                self.assertIn(f"feed {state}", trace.reason_detail)
                self.assertIsNone(rt.ledger.open)

    def test_feed_turning_unhealthy_blocks_new_entries_but_keeps_exit_management(self):
        rt = self._rt()
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")
        rt.feed_health.assessment = _assessment(fa.FEED_RECONCILING, fa.REASON_RECONCILIATION_IN_PROGRESS)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, rtm.BLOCK_HEALTH)
        self.assertIn("feed RECONCILING", trace.reason_detail)
        self.assertEqual(rt.state, rtm.MONITOR_ONLY)
        status = rt.feed_health_status()
        self.assertTrue(status["open_position"])
        self.assertIn("exit management", status["open_position_warning"])
        self.assertIsNotNone(rt.ledger.open, "an unhealthy feed never liquidates")
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=1))
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")

    def test_verified_recovery_resumes_entries_without_operator_recover(self):
        rt = self._rt(fa.FEED_DEGRADED)
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        rt.evaluate(now=NOW, stop=_stop(), target=None)
        confirming = dataclasses.replace(_assessment(fa.FEED_HEALTHY), admissible=False,
                                         reason_code=fa.REASON_RECOVERY_UNCONFIRMED)
        rt.feed_health.assessment = confirming
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "BLOCKED")
        rt.feed_health.assessment = _assessment(fa.FEED_HEALTHY)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "ADMITTED")
        self.assertEqual(rt.state, rtm.TRADING)

    def test_feed_source_failure_is_unknown_and_blocks(self):
        rt = self._rt()
        rt.feed_health.assessment = RuntimeError("source crashed")
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        self.assertEqual(rt.feed_health_status()["state"], fa.FEED_UNKNOWN)
        self.assertFalse(rt.feed_health_status()["admissible"])

    def test_pending_reconciliation_blocks_without_a_feed_gate(self):
        rt = _runtime(reconciliation=ReconSource(pending_windows=1, caught_up=False))
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, "BLOCKED")

    def test_monitor_only_does_not_reassess_without_a_feed_gate(self):
        source = ReconSource(failed_windows=1, caught_up=False)
        rt = _runtime(reconciliation=source)
        rt.start(NOW)
        source.set(failed_windows=0, caught_up=True)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).reason_code, rtm.BLOCK_NOT_TRADING)
        self.assertEqual(rt.recover(NOW), rtm.TRADING)


class CollectorReconciliationAdapterTests(unittest.TestCase):
    def _source(self):
        c = CollectorFile()
        self.addCleanup(c._dir.cleanup)
        return c

    def test_no_dated_record_is_unknown_not_caught_up(self):
        c = self._source()
        self.assertEqual(reconciliation_view(CollectorRecordReconciliation(c.source)).state, UNKNOWN)

    def test_healthy_record_is_healthy_and_pending_windows_are_not(self):
        c = self._source()
        c.append("status", collector_status(**_summary(_at(10))), NOW)
        adapter = CollectorRecordReconciliation(c.source)
        self.assertEqual(reconciliation_view(adapter).state, HEALTHY)
        c.append("status", collector_status(**_summary(_at(10), **RECONCILING)), NOW)
        self.assertNotEqual(reconciliation_view(adapter).state, HEALTHY)

    def test_missing_field_and_exit_record_are_unknown(self):
        c = self._source()
        partial = {k: v for k, v in _summary(_at(10)).items() if k != "caught_up"}
        c.append("status", partial, NOW)
        adapter = CollectorRecordReconciliation(c.source)
        self.assertEqual(reconciliation_view(adapter).state, UNKNOWN)
        c.append("final_status", _summary(_at(10)), NOW)
        self.assertEqual(reconciliation_view(adapter).state, UNKNOWN)

    def test_production_factories_bind_real_evidence_not_a_fixed_healthy_stub(self):
        factories = production_live_paper_factories()
        self.assertIsNotNone(factories.build_feed_health)
        with self.assertRaises(LivePaperComposeError):
            _default_build_reconciliation(LivePaperComposeContext(clock_start=NOW))
        from src.desk_ops import live_paper_app, live_paper_operator

        for module in (live_paper_app, live_paper_operator):
            text = inspect.getsource(module)
            self.assertNotIn("build_reconciliation_from_status", text)
            self.assertNotIn("caught_up=True", text)


class SupervisorEngineAgreementTests(unittest.TestCase):
    SCENARIOS = {
        "healthy": {},
        "reconciling": RECONCILING,
        "reconciling_reported_caught_up": {**RECONCILING, "caught_up": True},
        "reconciliation_failed": dict(failed_windows=1, caught_up=False),
        "disconnected": DISCONNECTED,
        "persistence_degraded": dict(persistence_healthy=False),
        "duplicates_only": dict(rejected_ticks=4, duplicate_ticks=4, issue_counts={"duplicate_tick": 4}),
    }

    def test_supervisor_gate_and_engine_contract_agree(self):
        now = _at(10)
        for name, overrides in self.SCENARIOS.items():
            with self.subTest(name):
                summary = _summary(now, **overrides)
                snap = OperationalFeedMonitor(calendar=_calendar()).assess(
                    collector_summary=summary, collector_alive=True, now=now, emit_alerts=False)
                supervisor = PaperRunnerFeedGate._map(snap)
                engine = _classify(summary, now)
                self.assertEqual(supervisor.healthy, engine.admissible)

    def test_supervisor_gate_closes_the_reconciling_with_caught_up_hole(self):
        now = _at(10)
        snap = OperationalFeedMonitor(calendar=_calendar()).assess(
            collector_summary=_summary(now, **{**RECONCILING, "caught_up": True}),
            collector_alive=True, now=now, emit_alerts=False)
        self.assertTrue(snap.is_operational_healthy, "precondition: the L10.3 monitor alone passes this")
        decision = PaperRunnerFeedGate._map(snap)
        self.assertFalse(decision.healthy)
        self.assertEqual(decision.reason_code, REASON_RECONCILIATION_INCOMPLETE)
        self.assertEqual(decision.feed_state, fa.FEED_RECONCILING)


@unittest.skip(
    "M3 data compliance: LivePaperApplication.start() refuses Kite live data in PAPER; feed-gate admission "
    "semantics remain covered by RuntimeFeedGateTests and the refusal by tests/test_m3_kite_data_compliance.py"
)
class LivePaperAppTests(unittest.TestCase):
    def _app(self, feed, reconciliation=None):
        from src.desk_ops.config import paper_live_data_config
        from src.desk_ops.live_paper_app import LivePaperApplication, LivePaperAppPaths
        from src.desk_ops.live_paper_provider import mocked_ready_factories
        from tests.test_m16_3_live_paper_app import (
            FakeTicker, _collector, _ingest_full, _live_feed, _stop_for, _underlying,
        )

        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        tmp = tempfile.TemporaryDirectory(prefix="m2_app_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        factories = dataclasses.replace(
            mocked_ready_factories(live_feed=live, underlying=_underlying(), collector=_collector(),
                                   reconciliation=reconciliation or ReconSource(), stop=stop,
                                   config=paper_live_data_config(),
                                   ticker=FakeTicker()),
            build_feed_health=lambda _ctx, _collector: feed)
        app = LivePaperApplication(
            paths=LivePaperAppPaths(journal=Path(tmp.name) / "paper.sqlite"), factories=factories,
            clock_start=NOW, session_end=NOW + timedelta(seconds=30),
            confirm_live_market_data_paper=True, connect_on_start=False,
            sleeper=lambda _d: time.sleep(0.01))
        self.addCleanup(lambda: app.stop())
        return app

    def test_start_with_reconciling_feed_runs_without_admission_and_says_why(self):
        app = self._app(_ScriptedFeed(_assessment(fa.FEED_RECONCILING, fa.REASON_RECONCILIATION_IN_PROGRESS)))
        snap = app.start()
        self.assertFalse(snap["admits_allowed"])
        self.assertEqual(snap["runtime_state"], rtm.MONITOR_ONLY)
        self.assertEqual(snap["paper_admission"]["state"], "BLOCKED")
        self.assertIn("feed RECONCILING", snap["paper_admission"]["reason"])
        self.assertEqual(snap["feed_health"]["state"], fa.FEED_RECONCILING)
        json.dumps(snap, default=str)  # what /api/snapshot serves

    def test_healthy_feed_reports_admission_consistently(self):
        app = self._app(_ScriptedFeed(_assessment(fa.FEED_HEALTHY, fa.REASON_HEALTHY)))
        snap = app.start()
        self.assertEqual(snap["feed_health"]["state"], fa.FEED_HEALTHY)
        self.assertEqual(snap["paper_admission"]["state"], "ALLOWED" if snap["admits_allowed"] else "BLOCKED")

    def test_degraded_reconciliation_starts_without_admission(self):
        app = self._app(_ScriptedFeed(_assessment(fa.FEED_HEALTHY, fa.REASON_HEALTHY)),
                        reconciliation=ReconSource(failed_windows=1, caught_up=False))
        snap = app.start()
        self.assertFalse(snap["admits_allowed"])
        self.assertEqual(snap["runtime_state"], rtm.MONITOR_ONLY)
        self.assertIn("reconciliation DEGRADED", snap["paper_admission"]["reason"])
        report = app._harness.preflight(NOW)
        check = {c.name: c for c in report.checks}["reconciliation_complete"]
        self.assertFalse(check.ok)
        self.assertFalse(report.admissions_ready)

    def test_resume_is_refused_while_the_feed_is_unhealthy(self):
        feed = _ScriptedFeed(_assessment(fa.FEED_HEALTHY, fa.REASON_HEALTHY))
        app = self._app(feed)
        app.start()
        app.pause()
        feed.assessment = _assessment(fa.FEED_DEGRADED, fa.REASON_FEED_STALE)
        resumed = app.resume()
        self.assertEqual(resumed["app_state"], "PAUSED")
        self.assertIn("feed_DEGRADED", resumed["reason"])
        self.assertFalse(resumed["admits_allowed"])
        self.assertEqual(resumed["orders_placed"], 0)


class _Lock:
    active = True

    def __init__(self, _path):
        pass

    def is_locked_by_other(self):
        return _Lock.active


class DesktopBoundaryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        isolation.assert_outside_protected(self, self.root)
        (self.root / "logs").mkdir()
        self.now = _at(10)
        patcher = mock.patch("src.desktop_app.boundary.SingleInstanceCollectorLock", _Lock)
        patcher.start()
        self.addCleanup(patcher.stop)
        _Lock.active = True

    def _write(self, summary: dict, age_seconds: float = 5.0):
        path = self.root / "logs" / "nifty_collector_status.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"event": "status", "status": summary}) + "\n")
        stamp = self.now.timestamp() - age_seconds
        os.utime(path, (stamp, stamp))

    def _boundary(self, paper_app=None):
        from src.desktop_app.boundary import LocalDeskEngineBoundary

        return LocalDeskEngineBoundary(project_root=self.root, calendar=_calendar(), now_fn=lambda: self.now,
                                       paper_app=paper_app, journal_path=self.root / "paper.sqlite")

    def test_reconciling_is_displayed_as_reconciling_and_blocks_admission(self):
        self._write(_summary(self.now, **RECONCILING))
        dash = self._boundary().read_dashboard()
        self.assertEqual(dash.feed_overall_state, "HEALTHY")  # raw M2 value preserved
        self.assertTrue(dash.feed_status_display.startswith("RECONCILING"))
        self.assertEqual(dash.feed_display_kind, "RECONCILING")
        self.assertEqual(dash.feed_health_state, fa.FEED_RECONCILING)
        self.assertEqual(dash.paper_admission, "BLOCKED")
        self.assertIn("RECONCILIATION_IN_PROGRESS", dash.paper_admission_reason)

    def test_healthy_admission_requires_fresh_changing_evidence(self):
        self._write(_summary(self.now))
        boundary = self._boundary()
        first = boundary.read_dashboard()
        self.assertEqual((first.feed_health_state, first.paper_admission, first.feed_recovery_status),
                         (fa.FEED_HEALTHY, "BLOCKED", fa.RECOVERY_CONFIRMING))
        self.assertEqual(boundary.read_dashboard().paper_admission, "BLOCKED", "unchanged log re-read")
        self._write(_summary(self.now), age_seconds=1.0)
        allowed = boundary.read_dashboard()
        self.assertEqual(allowed.paper_admission, "ALLOWED")
        self.assertEqual(allowed.health_evidence_age, "1s")

    def test_stale_log_and_inactive_collector_never_read_as_admissible(self):
        self._write(_summary(self.now), age_seconds=600)
        self.assertEqual(self._boundary().read_dashboard().feed_health_state, fa.FEED_UNKNOWN)
        _Lock.active = False
        dash = self._boundary().read_dashboard()
        self.assertEqual((dash.feed_health_state, dash.paper_admission), (fa.FEED_DISCONNECTED, "BLOCKED"))

    def test_missing_status_log_is_unknown(self):
        dash = self._boundary().read_dashboard()
        self.assertEqual((dash.feed_health_state, dash.paper_admission), (fa.FEED_UNKNOWN, "BLOCKED"))

    def test_attached_engine_assessment_is_authoritative(self):
        self._write(_summary(self.now))
        engine = _assessment(fa.FEED_RECONCILING, fa.REASON_RECONCILIATION_IN_PROGRESS).to_dict()
        paper = SimpleNamespace(snapshot=lambda: {"feed_health": engine, "pnl": {}})
        from src.desktop_app.models import DATA_SOURCE_LIVE

        dash = self._boundary(paper_app=paper).read_dashboard()
        self.assertEqual((dash.feed_health_state, dash.paper_admission, dash.feed_health_source),
                         (fa.FEED_RECONCILING, "BLOCKED", DATA_SOURCE_LIVE))

    def test_remote_engine_assessment_overrides_and_malformed_fails_closed(self):
        from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary

        self._write(_summary(self.now))
        remote = RemoteDeskEngineBoundary("http://127.0.0.1:9", local_boundary=self._boundary(),
                                          timeout_seconds=0.2, now_fn=lambda: self.now)
        engine = _assessment(fa.FEED_DEGRADED, fa.REASON_FEED_STALE).to_dict()
        dash = remote.read_dashboard(snap={"app_state": "RUNNING", "feed_health": engine})
        self.assertEqual((dash.feed_health_state, dash.paper_admission), (fa.FEED_DEGRADED, "BLOCKED"))
        bad = remote.read_dashboard(snap={"app_state": "RUNNING", "feed_health": {"state": "HEALTHY"}})
        self.assertEqual((bad.feed_health_state, bad.paper_admission), (fa.FEED_UNKNOWN, "BLOCKED"))

    def test_snapshot_defaults_fail_closed(self):
        from src.desktop_app.models import DashboardSnapshot

        fields = {f.name: f.default for f in dataclasses.fields(DashboardSnapshot)}
        self.assertEqual(fields["feed_health_state"], "UNKNOWN")
        self.assertEqual(fields["paper_admission"], "BLOCKED")


class MonitoringPresentationTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication([])

    def test_badge_palette_colours_feed_states(self):
        from src.qorvex_ui.widgets import badge_palette

        emerald = badge_palette("HEALTHY")[2]
        amber = badge_palette("AMBER")[2]
        crimson = badge_palette("CRITICAL")[2]
        self.assertEqual(badge_palette("RECONCILING")[2], amber)
        self.assertEqual(badge_palette("FEED_CONNECTING")[2], amber)
        for kind in ("FEED_DISCONNECTED", "DISCONNECTED", "FEED_STALE", "RECONCILIATION_DEGRADED",
                     "PERSISTENCE_DEGRADED", "DATA_QUALITY_DEGRADED", "DEGRADED"):
            self.assertEqual(badge_palette(kind)[2], crimson, kind)
        for kind in ("UNKNOWN", "RECONCILING", "FEED_STALE", "DISCONNECTED"):
            self.assertNotEqual(badge_palette(kind)[2], emerald, kind)

    def test_system_monitoring_shows_reconciling_and_why_admission_is_blocked(self):
        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from src.qorvex_ui.screens import SystemMonitoringScreen
        from src.qorvex_ui.widgets import badge_palette

        with tempfile.TemporaryDirectory() as tmp:
            base = LocalDeskEngineBoundary(project_root=Path(tmp), now_fn=lambda: _at(10)).read_dashboard()
        snap = dataclasses.replace(
            base, feed_overall_state="HEALTHY", feed_display_kind="RECONCILING",
            feed_status_display="RECONCILING (historical candle reconciliation in progress)",
            feed_health_state="RECONCILING", paper_admission="BLOCKED",
            paper_admission_reason="RECONCILING — RECONCILIATION_IN_PROGRESS: in progress",
            feed_recovery_status="REQUIRED", health_evidence_age="4s", feed_health_source="READ_ONLY")
        sm = SystemMonitoringScreen()
        sm.render(snap)
        cells = sm.tab_mkt_matrix._cells
        self.assertTrue(cells["Feed Status"].text().startswith("RECONCILING"))
        self.assertIn(badge_palette("RECONCILING")[2], cells["Feed Status"].styleSheet())
        self.assertIn("BLOCKED", cells["PAPER Admission"].text())
        self.assertIn("RECONCILIATION_IN_PROGRESS", cells["PAPER Admission"].text())
        self.assertIn(badge_palette("CRITICAL")[2], cells["PAPER Admission"].styleSheet())
        self.assertIn("evidence 4s", cells["Feed Health (M2)"].text())


class SafetyTests(unittest.TestCase):
    def test_execution_gates_remain_closed(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
