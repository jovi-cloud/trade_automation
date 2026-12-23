"""Desk health integration with the real reconciler and collector status interfaces.

Offline and synthetic only: status objects are real ReconciliationStatus instances, and collector
evidence is read from a temporary JSONL file in the format collector_cli writes. No database,
Kite, collector process, or broker is used.
"""

import json
import tempfile
import types
import unittest
from datetime import timedelta
from pathlib import Path

from src.desk_ops import monitoring as mon
from src.desk_ops import runtime as rtm
from src.desk_ops.health import (
    CRITICAL, DEGRADED, HEALTHY, UNKNOWN, WARNING, CollectorStatusSource, collector_view_for,
    reconciliation_view,
)
from tests.test_desk_ops import (
    NOW, CollectorFile, ReconSource, _runtime, collector_status, recon_status,
)


def _codes(alerts):
    return {a.code: a.severity for a in alerts}


class ReconciliationHealthTests(unittest.TestCase):
    def test_healthy_reconciler_is_healthy_with_no_alerts(self):
        v = reconciliation_view(ReconSource())
        self.assertEqual(v.state, HEALTHY)
        self.assertEqual(v.alerts, ())
        self.assertTrue(v.caught_up)

    def test_unresolved_gaps_without_exhaustion_is_a_warning(self):
        v = reconciliation_view(ReconSource(unresolved_missing_bars=5, unresolved_gap_windows=1,
                                            exhausted_gap_windows=0))
        self.assertEqual(_codes(v.alerts), {"RECON_UNRESOLVED_GAPS": WARNING})
        self.assertEqual(v.state, DEGRADED)
        self.assertEqual(v.unresolved_missing_bars, 5)

    def test_unresolved_gaps_with_exhausted_retries_is_critical(self):
        v = reconciliation_view(ReconSource(unresolved_missing_bars=5, unresolved_gap_windows=1,
                                            exhausted_gap_windows=1, failed_windows=1))
        self.assertEqual(_codes(v.alerts)["RECON_UNRESOLVED_GAPS"], CRITICAL)
        self.assertEqual(v.state, CRITICAL)

    def test_failed_parked_windows_are_reported(self):
        v = reconciliation_view(ReconSource(failed_windows=2, caught_up=False))
        self.assertEqual(_codes(v.alerts)["RECON_PARKED_WINDOWS"], WARNING)
        self.assertEqual(v.failed_windows, 2)
        self.assertNotEqual(v.state, HEALTHY)

    def test_session_expiry_is_critical_and_not_duplicated_as_parked_windows(self):
        v = reconciliation_view(ReconSource(session_expired=True, failed_windows=3, caught_up=False))
        codes = _codes(v.alerts)
        self.assertEqual(codes["RECON_SESSION_EXPIRED"], CRITICAL)
        self.assertNotIn("RECON_PARKED_WINDOWS", codes)
        self.assertEqual(v.state, CRITICAL)

    def test_capacity_exhaustion_is_critical(self):
        v = reconciliation_view(ReconSource(capacity_exhausted=True, caught_up=False))
        self.assertEqual(_codes(v.alerts)["RECON_CAPACITY_EXHAUSTED"], CRITICAL)
        self.assertEqual(v.state, CRITICAL)

    def test_in_flight_work_is_reported_but_not_alerted_when_caught_up(self):
        v = reconciliation_view(ReconSource(in_flight_windows=1, caught_up=True))
        self.assertEqual(v.in_flight_windows, 1)
        self.assertEqual(v.alerts, ())
        self.assertEqual(v.state, HEALTHY)

    def test_not_caught_up_is_never_healthy(self):
        v = reconciliation_view(ReconSource(caught_up=False))
        self.assertEqual(_codes(v.alerts), {"RECON_NOT_CAUGHT_UP": WARNING})
        self.assertEqual(v.state, DEGRADED)

    def test_missing_source_is_unknown_not_healthy(self):
        v = reconciliation_view(None)
        self.assertEqual(v.state, UNKNOWN)
        self.assertEqual(_codes(v.alerts), {"RECONCILIATION_SOURCE_MISSING": WARNING})

    def test_status_that_raises_is_unknown(self):
        source = ReconSource()
        source.error = RuntimeError("boom")
        v = reconciliation_view(source)
        self.assertEqual(v.state, UNKNOWN)
        self.assertIn("RECONCILIATION_STATUS_UNAVAILABLE", _codes(v.alerts))

    def test_status_that_returns_none_is_unknown(self):
        class Empty:
            def status(self):
                return None

        self.assertEqual(reconciliation_view(Empty()).state, UNKNOWN)

    def test_status_missing_a_field_is_unknown_not_healthy(self):
        class Partial:
            def status(self):
                return types.SimpleNamespace(reconcile_healthy=True, caught_up=True)

        v = reconciliation_view(Partial())
        self.assertEqual(v.state, UNKNOWN)
        self.assertIn("RECONCILIATION_STATUS_INCOMPLETE", _codes(v.alerts))

    def test_recovery_from_degraded_to_healthy(self):
        source = ReconSource(failed_windows=2, caught_up=False)
        self.assertEqual(reconciliation_view(source).state, DEGRADED)
        source.set(failed_windows=0, caught_up=True)
        self.assertEqual(reconciliation_view(source).state, HEALTHY)

    def test_critical_reconciliation_blocks_admission_at_startup(self):
        rt = _runtime(reconciliation=ReconSource(session_expired=True, caught_up=False))
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        gate = [c for c in rt.startup_checks if c.name == "reconciliation"][0]
        self.assertFalse(gate.ok)
        self.assertEqual(gate.detail, CRITICAL)

    def test_unknown_reconciliation_blocks_admission(self):
        rt = _runtime()
        rt.reconciliation = None
        self.assertEqual(rt.start(NOW), rtm.MONITOR_ONLY)
        gate = [c for c in rt.startup_checks if c.name == "reconciliation"][-1]
        self.assertFalse(gate.ok)
        self.assertEqual(gate.detail, UNKNOWN)


class CollectorHealthTests(unittest.TestCase):
    def test_fresh_healthy_collector_is_healthy(self):
        c = CollectorFile()
        v = c.append("status", collector_status(), NOW)
        self.assertEqual((v.state, v.process, v.evidence), (HEALTHY, "ALIVE", "FRESH"))
        self.assertEqual(v.alerts, ())
        self.assertEqual(v.dropped_ticks, 0)

    def test_collector_process_down_is_critical(self):
        c = CollectorFile(process_alive=False)
        v = c.append("status", collector_status(), NOW)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_DOWN": CRITICAL})
        self.assertEqual(v.state, CRITICAL)
        self.assertNotEqual(v.state, HEALTHY)

    def test_stale_status_is_unknown_not_healthy_and_not_critical(self):
        c = CollectorFile(max_age=120)
        c.append("status", collector_status(), NOW)
        v = c.observe(NOW + timedelta(minutes=5))
        self.assertEqual(v.evidence, "STALE")
        self.assertEqual(v.state, UNKNOWN)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_STATUS_STALE": WARNING})

    def test_record_already_present_at_startup_is_not_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.jsonl"
            path.write_text(json.dumps({"event": "status", "status": collector_status()}) + "\n", encoding="utf-8")
            source = CollectorStatusSource(status_log_path=path, process_alive=lambda: True)
            first = source.observe(NOW, max_age_seconds=120)
            self.assertEqual((first.evidence, first.state), ("UNDATED", UNKNOWN))
            self.assertIsNone(first.persistence_healthy)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"event": "status", "status": collector_status()}) + "\n")
            second = source.observe(NOW + timedelta(seconds=30), max_age_seconds=120)
            self.assertEqual((second.evidence, second.state), ("FRESH", HEALTHY))

    def test_persistence_failure_is_critical(self):
        c = CollectorFile()
        v = c.append("status", collector_status(persistence_healthy=False, last_persistence_error="disk full"), NOW)
        self.assertEqual(_codes(v.alerts)["PERSISTENCE_FAILURE"], CRITICAL)
        self.assertIn("disk full", v.alerts[0].detail)
        self.assertEqual(v.state, CRITICAL)

    def test_unpersisted_candles_are_critical_even_if_health_flag_is_true(self):
        c = CollectorFile()
        v = c.append("status", collector_status(unpersisted_candles=3), NOW)
        self.assertEqual(_codes(v.alerts)["PERSISTENCE_FAILURE"], CRITICAL)

    def test_capacity_exhaustion_in_collector_is_critical(self):
        c = CollectorFile()
        v = c.append("status", collector_status(capacity_exhausted=True), NOW)
        self.assertEqual(_codes(v.alerts)["PERSISTENCE_FAILURE"], CRITICAL)

    def test_backpressure_and_dropped_ticks_are_warnings(self):
        c = CollectorFile()
        v = c.append("status", collector_status(backpressure_active=True, dropped_ticks=4,
                                                backpressure_dropped_ticks=2), NOW)
        codes = _codes(v.alerts)
        self.assertEqual(codes["BACKPRESSURE_ACTIVE"], WARNING)
        self.assertEqual(codes["DROPPED_TICKS"], WARNING)
        self.assertEqual(v.dropped_ticks, 4)
        self.assertEqual(v.state, DEGRADED)

    def test_persistence_disabled_is_a_warning(self):
        c = CollectorFile()
        v = c.append("status", collector_status(persistence_enabled=False), NOW)
        self.assertEqual(_codes(v.alerts), {"PERSISTENCE_DISABLED": WARNING})

    def test_final_exit_error_is_critical_without_duplicate_down_alert(self):
        c = CollectorFile(process_alive=False)
        v = c.append("final_status", collector_status(exit_code=11, exit_reasons=["shutdown unclean"],
                                                      shutdown_clean=False), NOW)
        codes = _codes(v.alerts)
        self.assertEqual(codes["COLLECTOR_EXIT_ERROR"], CRITICAL)
        self.assertEqual(codes["COLLECTOR_SHUTDOWN_UNCLEAN"], WARNING)
        self.assertNotIn("COLLECTOR_DOWN", codes)
        self.assertEqual(v.exit_code, 11)
        self.assertEqual(v.exit_reasons, ("shutdown unclean",))

    def test_clean_exit_is_reported_as_down(self):
        c = CollectorFile(process_alive=False)
        v = c.append("final_status", collector_status(exit_code=0), NOW)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_DOWN": CRITICAL})

    def test_exit_record_while_process_alive_is_a_conflict_not_healthy(self):
        c = CollectorFile(process_alive=True)
        v = c.append("final_status", collector_status(exit_code=0), NOW)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_STATUS_CONFLICT": WARNING})
        self.assertEqual(v.state, UNKNOWN)

    def test_missing_collector_source_is_unknown_not_healthy(self):
        v = collector_view_for(None, NOW, max_age_seconds=120)
        self.assertEqual(v.state, UNKNOWN)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_SOURCE_MISSING": WARNING})

    def test_missing_status_log_is_unknown(self):
        c = CollectorFile()
        v = c.observe(NOW)
        self.assertEqual((v.evidence, v.state), ("NONE", UNKNOWN))
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_STATUS_MISSING": WARNING})

    def test_unknown_process_liveness_is_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.jsonl"
            source = CollectorStatusSource(status_log_path=path, process_alive=None)
            source.observe(NOW, max_age_seconds=120)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"event": "status", "status": collector_status()}) + "\n")
            v = source.observe(NOW + timedelta(seconds=10), max_age_seconds=120)
            self.assertEqual(v.process, "UNKNOWN")
            self.assertEqual(v.state, UNKNOWN)
            self.assertEqual(_codes(v.alerts), {"COLLECTOR_PROCESS_UNKNOWN": WARNING})

    def test_process_that_raises_is_unknown(self):
        def broken():
            raise OSError("handle lost")

        with tempfile.TemporaryDirectory() as directory:
            source = CollectorStatusSource(status_log_path=Path(directory) / "x.jsonl", process_alive=broken)
            self.assertEqual(source.observe(NOW, max_age_seconds=120).process, "UNKNOWN")

    def test_partial_line_does_not_refresh_an_old_record(self):
        c = CollectorFile(max_age=120)
        c.append("status", collector_status(), NOW)
        with c.path.open("a", encoding="utf-8") as handle:
            handle.write('{"event":"status","status":{"dropped_ticks":0')  # no newline yet
        v = c.observe(NOW + timedelta(minutes=5))
        self.assertEqual(v.evidence, "STALE")

    def test_garbage_newest_line_does_not_refresh_an_old_record(self):
        c = CollectorFile(max_age=120)
        c.append("status", collector_status(), NOW)
        with c.path.open("a", encoding="utf-8") as handle:
            handle.write("not json at all\n")
        v = c.observe(NOW + timedelta(minutes=5))
        self.assertEqual(v.evidence, "STALE")
        self.assertEqual(v.state, UNKNOWN)

    def test_incomplete_status_record_is_unknown_not_healthy(self):
        incomplete = collector_status()
        del incomplete["dropped_ticks"]
        c = CollectorFile()
        v = c.append("status", incomplete, NOW)
        self.assertEqual(v.state, UNKNOWN)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_STATUS_INCOMPLETE": WARNING})

    def test_unbounded_freshness_is_unknown(self):
        c = CollectorFile(max_age=None)
        v = c.append("status", collector_status(), NOW)
        self.assertEqual(v.state, UNKNOWN)
        self.assertEqual(_codes(v.alerts), {"COLLECTOR_FRESHNESS_UNCONFIGURED": WARNING})

    def test_truncated_log_forgets_previous_evidence(self):
        c = CollectorFile(max_age=120)
        c.append("status", collector_status(), NOW)
        c.path.write_text("", encoding="utf-8")
        v = c.observe(NOW + timedelta(seconds=10))
        self.assertEqual(v.evidence, "UNDATED")
        self.assertEqual(v.state, UNKNOWN)

    def test_naive_time_is_rejected(self):
        c = CollectorFile()
        from datetime import datetime
        with self.assertRaises(ValueError):
            c.observe(datetime(2030, 1, 4, 10, 0))

    def test_recovery_from_degraded_to_healthy(self):
        c = CollectorFile()
        self.assertEqual(c.append("status", collector_status(persistence_healthy=False), NOW).state, CRITICAL)
        v = c.append("status", collector_status(), NOW + timedelta(minutes=1))
        self.assertEqual(v.state, HEALTHY)

    def test_stale_collector_blocks_the_admission_gate(self):
        rt = _runtime()
        rt.start(NOW)
        self.assertEqual(rt.state, rtm.TRADING)
        self.assertEqual(rt.recover(NOW + timedelta(minutes=5)), rtm.MONITOR_ONLY)
        gate = [c for c in rt.startup_checks if c.name == "collector"][-1]
        self.assertFalse(gate.ok)
        self.assertEqual(gate.detail, UNKNOWN)


class MonitoringIntegrationTests(unittest.TestCase):
    def test_healthy_desk_is_overall_healthy_with_no_unknown_subsystems(self):
        rt = _runtime(reconciliation=ReconSource())
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertEqual(d.overall, HEALTHY, [a.code for a in d.alerts])
        self.assertEqual(d.unknown_subsystems, ())
        self.assertEqual(d.reconciliation.state, HEALTHY)
        self.assertEqual(d.collector.state, HEALTHY)

    def test_multiple_failures_produce_one_alert_per_code(self):
        rt = _runtime(collector=CollectorFile(process_alive=False),
                      reconciliation=ReconSource(session_expired=True, failed_windows=2, caught_up=False))
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        codes = [a.code for a in d.alerts]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(d.overall, CRITICAL)
        self.assertTrue(d.has_critical)

    def test_unknown_subsystem_is_never_reported_as_healthy(self):
        c = CollectorFile(max_age=120)
        c.append("status", collector_status(), NOW)
        rt = _runtime(collector=c, reconciliation=ReconSource())
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW + timedelta(minutes=5))
        self.assertEqual(d.collector.state, UNKNOWN)
        self.assertIn("collector", d.unknown_subsystems)
        self.assertNotEqual(d.overall, HEALTHY)

    def test_missing_reconciliation_source_is_reported_unknown_not_healthy(self):
        rt = _runtime()
        rt.reconciliation = None
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertIn("reconciliation", d.unknown_subsystems)
        self.assertNotEqual(d.overall, HEALTHY)

    def test_recovery_clears_alerts_across_the_dashboard(self):
        c = CollectorFile()
        rt = _runtime(collector=c, reconciliation=ReconSource(failed_windows=1, caught_up=False))
        rt.start(NOW)
        degraded = mon.build_dashboard(rt, NOW)
        self.assertNotEqual(degraded.overall, HEALTHY)
        c.append("status", collector_status(persistence_healthy=False), NOW + timedelta(seconds=30))
        self.assertIn("PERSISTENCE_FAILURE", [a.code for a in mon.build_dashboard(rt, NOW + timedelta(seconds=30)).alerts])
        rt.reconciliation.set(failed_windows=0, caught_up=True)
        c.append("status", collector_status(), NOW + timedelta(minutes=1))
        healed = mon.build_dashboard(rt, NOW + timedelta(minutes=1))
        self.assertEqual(healed.collector.state, HEALTHY)
        self.assertEqual(healed.reconciliation.state, HEALTHY)
        # The synthetic option quotes are not refreshed in this test, so they are correctly still stale.
        self.assertEqual({a.code for a in healed.alerts}, {"STALE_QUOTES"})
        self.assertNotIn("collector", healed.unknown_subsystems)


if __name__ == "__main__":
    unittest.main()
