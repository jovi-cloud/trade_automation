"""Remaining-work programme, Phase 4: compliance engineering controls (synthetic only).

Static egress-IP verification, order-tag identification, central rate limiting, evidence archive and restore,
UI-independent emergency stop, and gated emergency cancel-all. No network, no broker, no real IPs (documentation
addresses only; documentation ranges are non-global and are rejected by design).
"""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.compliance import egress_ip as eg
from src.compliance import estop_cli
from src.compliance.audit_trail import AuditRetentionPolicy, AuditTrailStore
from src.compliance.rate_control import REQUEST_TYPE_MODIFY, REQUEST_TYPE_PLACE, CentralOrderRateController
from src.execution import gates
from src.execution.oms import emergency
from src.execution.oms.mock_broker import REJECT
from src.execution.oms.model import (
    BROKER_TAG_MAX_LEN,
    DEFAULT_TAG_PREFIX,
    OrderValidationError,
    broker_tag_for,
    validate_broker_tag,
)
from src.execution.oms.reconciliation import QORVEX_TAG_PREFIX
from src.execution.oms.service import OUTCOME_ACCEPTED, OUTCOME_REFUSED, ExecutionDisabledError, OrderManagementSystem
from src.operations import evidence_archive as ea
from tests import isolation
from tests.oms_fixtures import SYM, Stack, entry, exit_order

PRIMARY = "11.0.0.10"      # synthetic public addresses; not the owner's IPs
SECONDARY = "11.0.0.20"
OTHER = "11.0.0.77"


def setUpModule():
    isolation.install()


class _Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class EgressIpTests(_Tmp):
    def verifier(self, observed, *, primary=PRIMARY, secondary=SECONDARY, audit=None, clock=None):
        cfg = eg.EgressIpConfig(primary, secondary)
        provider = observed if callable(observed) or observed is None else (lambda: observed)
        return eg.EgressIpVerifier(cfg, provider, audit_store=audit, clock=clock)

    def test_configuration_validation(self):
        for primary, secondary in (("10.0.0.5", None), ("127.0.0.1", None), ("not-an-ip", None),
                                   (None, SECONDARY), (PRIMARY, PRIMARY), (PRIMARY, "192.168.1.1")):
            with self.subTest(primary=primary, secondary=secondary), self.assertRaises(eg.EgressIpError):
                eg.EgressIpConfig(primary, secondary)
        self.assertFalse(eg.EgressIpConfig(None).configured)

    def test_missing_config_file_is_unconfigured_and_fails_closed(self):
        cfg = eg.EgressIpConfig.from_file(self.dir / "absent.json")
        v = eg.EgressIpVerifier(cfg, lambda: PRIMARY)
        self.assertEqual(v.verify().status, eg.UNCONFIGURED)
        with self.assertRaises(eg.EgressIpError):
            v.assert_verified()

    def test_primary_secondary_mismatch_unavailable(self):
        self.assertEqual(self.verifier(PRIMARY).verify().status, eg.VERIFIED_PRIMARY)
        self.assertEqual(self.verifier(SECONDARY).verify().status, eg.VERIFIED_SECONDARY)
        self.assertEqual(self.verifier(OTHER).verify().status, eg.MISMATCH)
        self.assertEqual(self.verifier(None).verify().status, eg.UNAVAILABLE)

        def broken():
            raise TimeoutError("synthetic")

        self.assertEqual(self.verifier(broken).verify().status, eg.UNAVAILABLE)
        self.assertEqual(self.verifier(lambda: "garbage").verify().status, eg.UNAVAILABLE)
        with self.assertRaises(eg.EgressIpError):
            self.verifier(OTHER).assert_verified()

    def test_stale_evidence_is_rechecked(self):
        t = [datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)]
        observed = [PRIMARY]
        v = self.verifier(lambda: observed[0], clock=lambda: t[0])
        v.assert_verified()
        observed[0] = OTHER
        t[0] += timedelta(seconds=eg.DEFAULT_MAX_AGE_SECONDS + 1)
        with self.assertRaises(eg.EgressIpError):
            v.assert_verified()

    def test_evidence_recorded_with_masked_ip(self):
        audit = AuditTrailStore(self.dir / "audit.sqlite")
        self.verifier(OTHER, audit=audit).verify()
        events = audit.list_events(event_type="COMPLIANCE_DECISION")
        blob = json.dumps([e.payload for e in events], default=str) if hasattr(events[0], "payload") else str(events)
        self.assertIn("STATIC_IP", blob)
        self.assertIn("MISMATCH", blob)
        self.assertNotIn(OTHER, blob)
        self.assertTrue(audit.verify_integrity().valid)

    def test_gate_refuses_orders_on_mismatch_but_allows_cancel(self):
        s = Stack(self.dir / "stack")
        observed = [PRIMARY]
        s.gate.egress_verifier = eg.EgressIpVerifier(eg.EgressIpConfig(PRIMARY), lambda: observed[0], clock=s.clock)
        self.assertEqual(s.submit(entry("e1")).outcome, OUTCOME_ACCEPTED)
        observed[0] = OTHER
        s.gate.egress_verifier.verify()
        res = s.submit(entry("e2", symbol="NIFTY26JAN24100CE"))
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("static_ip_mismatch", res.reason)
        self.assertEqual(s.oms.cancel("e1").outcome, OUTCOME_ACCEPTED)

    def test_real_broker_requires_static_ip_verification(self):
        s = Stack(self.dir / "stack")
        with mock.patch.object(gates, "order_mutation_enabled", return_value=True):
            with self.assertRaises(ExecutionDisabledError) as ctx:
                OrderManagementSystem(store=s.store, broker=object(), admission=s.gate, rate_controller=s.rate)
        self.assertIn("static_ip", str(ctx.exception))


class TagTests(unittest.TestCase):
    def test_tag_constraints_and_determinism(self):
        tag = broker_tag_for("client-order-1")
        self.assertEqual(tag, broker_tag_for("client-order-1"))
        self.assertEqual(len(tag), BROKER_TAG_MAX_LEN)
        self.assertTrue(tag.isalnum())
        self.assertTrue(tag.startswith(DEFAULT_TAG_PREFIX))
        self.assertEqual(QORVEX_TAG_PREFIX, DEFAULT_TAG_PREFIX)
        self.assertTrue(broker_tag_for("x", prefix="QB01").startswith("QB01"))
        self.assertNotEqual(broker_tag_for("a"), broker_tag_for("b"))

    def test_malformed_prefixes_and_tags_rejected(self):
        for prefix in ("", "Q", "TOOLONG", "Q-X", "qx", "Q X"):
            with self.subTest(prefix=prefix), self.assertRaises(OrderValidationError):
                broker_tag_for("c", prefix=prefix)
        for tag in ("", "has space", "a" * 21, "dash-ed", None):
            with self.subTest(tag=tag), self.assertRaises(OrderValidationError):
                validate_broker_tag(tag)

    def test_tag_survives_lifecycle(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s = Stack(Path(tmp))
            s.submit(entry("life-1"))
            s.fill("life-1")
            s.oms.sync_order("life-1")
            again = s.rebuild()
            order = again.store.get("life-1")
            self.assertEqual(order.broker_tag, broker_tag_for("life-1"))
            self.assertEqual(again.store.get_by_tag(order.broker_tag).client_order_id, "life-1")


class RateLimiterTests(_Tmp):
    T = datetime(2026, 1, 5, 4, 0, 0, tzinfo=timezone.utc)

    def test_counts_persist_across_instances_and_include_modifications(self):
        db = self.dir / "rate.sqlite"
        a = CentralOrderRateController(db_path=db, clock_fn=lambda: self.T)
        allowed = [a.check_and_consume(exchange="NFO", correlation_id=f"p{i}", now=self.T,
                                       request_type=REQUEST_TYPE_MODIFY if i % 2 else REQUEST_TYPE_PLACE).allowed
                   for i in range(12)]
        self.assertEqual(allowed.count(True), 5)  # broker rolling-1s limit applies to modifies too
        b = CentralOrderRateController(db_path=db, clock_fn=lambda: self.T)
        self.assertFalse(b.check_and_consume(exchange="NFO", correlation_id="after-restart", now=self.T).allowed)

    def test_uncertain_state_fails_closed(self):
        db = self.dir / "rate.sqlite"
        c = CentralOrderRateController(db_path=db, clock_fn=lambda: self.T)
        with closing(sqlite3.connect(db)) as conn, conn:
            for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                conn.execute(f'DROP TABLE "{name}"')
        dec = c.check_and_consume(exchange="NFO", correlation_id="x", now=self.T)
        self.assertFalse(dec.allowed)
        self.assertIn("uncertain_rate_state", dec.reason)
        naive = c.check_and_consume(exchange="NFO", correlation_id="y", now=self.T.replace(tzinfo=None))
        self.assertFalse(naive.allowed)


class EvidenceArchiveTests(_Tmp):
    def test_archive_verify_restore_and_tamper_detection(self):
        s = Stack(self.dir / "stack")
        s.submit(entry("a1"))
        s.fill("a1")
        s.oms.sync_order("a1")
        s.runner.startup()
        result = ea.archive_evidence(audit_store=s.audit, oms_dir=s.dir, archive_root=self.dir / "archive",
                                     clock=s.clock)
        self.assertTrue(result.ok, result.problems)
        self.assertGreater(result.audit_event_count, 0)
        self.assertIn("oms", result.oms_files)
        self.assertIn("reconciliation", result.oms_files)
        self.assertEqual(ea.verify_archive(result.archive_dir), [])
        archived = result.archive_dir / "oms" / "oms.sqlite"
        data = bytearray(archived.read_bytes())
        data[-10] ^= 0xFF
        archived.write_bytes(bytes(data))
        self.assertTrue(any("sha256_mismatch:oms" in p for p in ea.verify_archive(result.archive_dir)))
        self.assertEqual(s.store.verify_event_chain(), [])  # operational store untouched

    def test_retention_report_never_deletes(self):
        s = Stack(self.dir / "stack")
        s.submit(entry("r1"))
        before = len(s.audit.list_events())
        rep = ea.retention_report(s.audit, AuditRetentionPolicy(retention_days=1),
                                  as_of=datetime(2030, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(rep["action"], "REPORT_ONLY_NO_DELETION")
        self.assertEqual(rep["eligible_for_archival_purge"], before)
        self.assertEqual(len(s.audit.list_events()), before)


class EmergencyControlTests(_Tmp):
    def test_estop_cli_blocks_entries_without_ui(self):
        s = Stack(self.dir / "stack")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = estop_cli.main(["--db", str(s.dir / "estop.sqlite"), "--audit-db", str(s.dir / "audit.sqlite"),
                                 "activate", "--actor", "owner", "--reason", "synthetic drill"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["stopped"])
        res = s.submit(entry("blocked"))
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("admission_refused", res.reason)
        out: list[str] = []
        self.assertEqual(estop_cli.main(["--db", str(s.dir / "estop.sqlite"), "status"], out=out.append), 0)
        self.assertTrue(json.loads(out[0])["admissions_blocked"])
        self.assertEqual(estop_cli.main(["--db", str(self.dir / "none.sqlite"), "status"], out=out.append), 2)

    def test_cancel_all_cancels_open_orders_and_reports_positions(self):
        s = Stack(self.dir / "stack")
        s.submit(entry("f1"))
        s.fill("f1")
        s.oms.sync_order("f1")
        self.assertEqual(s.submit(exit_order("w1")).outcome, OUTCOME_ACCEPTED)
        rep = emergency.cancel_all_open(s.oms, operator="owner", reason="drill", audit_store=s.audit, now=s.clock())
        self.assertEqual(rep.status, emergency.STATUS_COMPLETED)
        self.assertEqual(rep.cancelled, ["w1"])
        self.assertEqual(rep.open_positions, {f"NFO:{SYM}": 75})
        self.assertTrue(s.audit.verify_integrity().valid)

    def test_cancel_all_reports_refusals_as_incomplete(self):
        s = Stack(self.dir / "stack")
        s.submit(entry("w1"))
        s.broker.script_cancel(REJECT)
        rep = emergency.cancel_all_open(s.oms, operator="owner", reason="drill")
        self.assertEqual(rep.status, emergency.STATUS_INCOMPLETE)
        self.assertNotIn("w1", rep.cancelled)

    def test_cancel_all_disabled_for_non_simulated_broker(self):
        calls = []
        fake = SimpleNamespace(_broker=object(), store=SimpleNamespace(list_orders=lambda *_: calls.append(1) or []),
                               cancel=lambda cid: calls.append(cid))
        rep = emergency.cancel_all_open(fake, operator="owner", reason="drill")
        self.assertEqual(rep.status, emergency.STATUS_DISABLED)
        self.assertEqual(calls, [])
        self.assertFalse(gates.BROKER_CANCEL_ALL_ENABLED)
        self.assertFalse(gates.broker_cancel_all_enabled())

    def test_safety_flags(self):
        self.assertFalse(gates.REAL_EXECUTION_AVAILABLE)
        self.assertFalse(gates.order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
