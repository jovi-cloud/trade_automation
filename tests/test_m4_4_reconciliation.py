"""QORVEX M4.4 OMS reconciliation: comparison, auto-resolution, persistence, gate integration,
triggers and fault injection. Synthetic only: deterministic mock broker, no network."""

from __future__ import annotations

import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.broker_models import BrokerOrderView, BrokerReadSnapshot  # noqa: E402
from src.execution.oms import reconciliation as R  # noqa: E402
from src.execution.oms import states as S  # noqa: E402
from src.execution.oms.mock_broker import READ_ERROR, READ_HANG, READ_INCOMPLETE, TIMEOUT_BEFORE_ACCEPT  # noqa: E402
from src.execution.oms.reconciliation_store import OUTCOME_BLOCKED, OUTCOME_CLEAN, OUTCOME_FAILED  # noqa: E402
from src.execution.oms.service import OUTCOME_ACCEPTED, OUTCOME_REFUSED, OUTCOME_UNCERTAIN  # noqa: E402
from tests.oms_fixtures import SYM, SYM2, Stack, entry, exit_order  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


class ReconBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.s = Stack(Path(self._tmp.name))
        self.s.runner.startup()

    def tearDown(self) -> None:
        self.s.broker.release.set()
        self.s.read.release.set()
        self._tmp.cleanup()

    def run_recon(self, trigger: str = R.TRIGGER_PERIODIC):
        self.s.clock.advance(1)
        return self.s.recon.run(trigger)

    def codes(self, run) -> set[str]:
        return {d.code for d in run.discrepancies}

    def blocking(self, run) -> set[str]:
        return set(run.blocking_codes)

    def acked(self, cid: str = "e1", **kw):
        res = self.s.submit(entry(cid, **kw))
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)
        return res.order


class SnapshotTests(ReconBase):
    def test_read_port_mirrors_broker_state(self):
        self.acked("e1")
        self.s.fill("e1", 75, "101")
        self.s.oms.sync_order("e1")
        self.acked("e2")
        oid2 = self.s.store.get("e2").broker_order_id
        self.s.broker.expire(oid2)
        snap = self.s.read.fetch_snapshot()
        self.assertTrue(snap.complete)
        views = {v.client_order_id: v for v in snap.orders}
        self.assertEqual(views[self.s.store.get("e1").broker_tag].status, "COMPLETE")
        self.assertEqual(views[self.s.store.get("e2").broker_tag].status, "CANCELLED")
        self.assertEqual(len(snap.trades), 1)
        self.assertEqual({(p.tradingsymbol, p.quantity) for p in snap.positions}, {(SYM, 75)})

    def test_empty_book_is_clean(self):
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)


class OrderComparisonTests(ReconBase):
    def test_unsynced_fill_is_auto_resolved_through_sync_order(self):
        self.acked()
        self.s.fill("e1", 75, "101")
        self.assertEqual(self.s.store.get("e1").state, S.ACKED)
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)
        info = [d for d in run.discrepancies if d.code == R.ORDER_STATE_MISMATCH]
        self.assertTrue(info and info[0].auto_resolved)
        self.assertEqual(self.s.store.get("e1").state, S.FILLED)
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)
        self.s.assert_consistent(self)

    def test_partial_fill_then_cancel_reconciles(self):
        self.acked(qty=150)
        self.s.fill("e1", 75, "100")
        self.s.broker.request_cancellation(self.s.store.get("e1").broker_order_id)
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)
        o = self.s.store.get("e1")
        self.assertEqual((o.state, o.filled_qty), (S.CANCELLED, 75))
        self.s.assert_consistent(self)

    def test_local_order_missing_from_broker_blocks(self):
        self.acked()
        self.s.broker.lose_order(self.s.store.get("e1").broker_order_id)
        run = self.run_recon()
        self.assertIn(R.LOCAL_ORDER_MISSING_FROM_BROKER, self.blocking(run))
        self.assertEqual(run.outcome, OUTCOME_BLOCKED)

    def test_uncertain_not_at_broker_blocks_and_times_out(self):
        self.s.broker.script_submit(TIMEOUT_BEFORE_ACCEPT)
        res = self.s.submit(entry("e1"))
        self.assertEqual(res.outcome, OUTCOME_UNCERTAIN)
        run = self.run_recon()
        self.assertIn(R.LOCAL_ORDER_MISSING_FROM_BROKER, self.blocking(run))
        self.assertNotIn(R.UNCERTAIN_UNRESOLVED_TIMEOUT, self.codes(run))
        self.s.clock.advance(121)
        run = self.run_recon()
        self.assertIn(R.UNCERTAIN_UNRESOLVED_TIMEOUT, self.blocking(run))
        self.assertEqual(self.s.broker_writes(), [("submit", self.s.store.get("e1").broker_tag)])
        res = self.s.oms.resolve_not_at_broker("e1", operator="owner", reason="confirmed absent")
        self.assertEqual(self.s.store.get("e1").state, S.REJECTED, res)
        self.assertEqual(self.run_recon().outcome, OUTCOME_CLEAN)

    def test_uncertain_found_at_broker_is_recovered_without_resubmission(self):
        from src.execution.oms.mock_broker import TIMEOUT_AFTER_ACCEPT

        self.s.broker.script_submit(TIMEOUT_AFTER_ACCEPT)
        self.assertEqual(self.s.submit(entry("e1")).outcome, OUTCOME_UNCERTAIN)
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)
        self.assertEqual(self.s.store.get("e1").state, S.ACKED)
        self.assertEqual(len(self.s.broker_writes()), 1)

    def _with_extra_orders(self, *views):
        self.s.read.external_orders.extend(views)

    @staticmethod
    def _view(oid: str, tag: str | None, status: str = "OPEN", symbol: str = SYM) -> BrokerOrderView:
        return BrokerOrderView(oid, tag, "NFO", symbol, status, 75, 0, 75, None)

    def test_unknown_qorvex_tagged_order_blocks(self):
        self._with_extra_orders(self._view("X1", "QXDEADBEEF0000000000"))
        self.assertIn(R.UNKNOWN_QORVEX_TAGGED_ORDER, self.blocking(self.run_recon()))

    def test_unmanaged_order_blocks_only_while_working(self):
        self._with_extra_orders(self._view("X1", "manual"))
        self.assertIn(R.UNMANAGED_BROKER_ORDER, self.blocking(self.run_recon()))
        self.s.read.external_orders[:] = [self._view("X1", "manual", status="CANCELLED")]
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)
        self.assertIn(R.UNMANAGED_BROKER_ORDER, self.codes(run))

    def test_tag_collision_and_duplicate_order_id_block(self):
        o = self.acked()
        self._with_extra_orders(self._view("X2", o.broker_tag), self._view(o.broker_order_id, "other"))
        run = self.run_recon()
        self.assertTrue({R.TAG_COLLISION, R.DUPLICATE_BROKER_ORDER_ID} <= self.blocking(run))

    def test_illegal_transition_stays_blocked(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.run_recon()
        self.assertEqual(self.s.store.get("e1").state, S.FILLED)
        real = self.s.read.fetch_snapshot

        def reopened():
            snap = real()
            orders = tuple(replace(v, status="OPEN", filled_quantity=0) for v in snap.orders)
            return replace(snap, orders=orders)

        with mock.patch.object(self.s.read, "fetch_snapshot", side_effect=reopened):
            run = self.run_recon()
        self.assertIn(R.ORDER_STATE_MISMATCH, self.blocking(run))
        self.assertEqual(self.s.store.get("e1").state, S.FILLED)


class TradeAndPositionTests(ReconBase):
    def test_changed_trade_ids_block_without_double_counting(self):
        self.acked(qty=150)
        self.s.fill("e1", 75, "100")
        self.run_recon()
        oid = self.s.store.get("e1").broker_order_id
        old = self.s.store.trades("e1")[0].trade_id
        self.s.broker.replace_trade_ids(oid, {old: "NEWID0001"})
        run = self.run_recon()
        self.assertTrue({R.TRADE_MISSING_LOCALLY, R.TRADE_UNKNOWN_AT_BROKER} <= self.blocking(run))
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)

    def test_trade_field_mismatch_blocks(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.run_recon()
        real = self.s.read.fetch_snapshot

        def repriced():
            snap = real()
            return replace(snap, trades=tuple(replace(t, average_price=Decimal("150")) for t in snap.trades))

        with mock.patch.object(self.s.read, "fetch_snapshot", side_effect=repriced):
            self.assertIn(R.TRADE_FIELD_MISMATCH, self.blocking(self.run_recon()))

    def test_duplicate_broker_trade_blocks(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.run_recon()
        self.s.read.duplicate_trades = True
        self.assertIn(R.DUPLICATE_BROKER_TRADE, self.blocking(self.run_recon()))
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)

    def test_position_mismatch_and_unmanaged_position_block(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.s.read.external_positions[("NFO", SYM)] = 75
        self.s.read.external_positions[("NFO", "BANKNIFTY26JAN50000PE")] = -30
        run = self.run_recon()
        self.assertTrue({R.POSITION_MISMATCH, R.UNMANAGED_BROKER_POSITION} <= self.blocking(run))
        self.assertIn(SYM, run.summary["mismatched_symbols"])

    def test_earlier_session_terminal_orders_are_not_flagged(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.run_recon()
        self.s.broker.lose_order(self.s.store.get("e1").broker_order_id)
        self.s.read.external_positions[("NFO", SYM)] = 75
        self.s.clock.advance(24 * 3600)
        run = self.run_recon()
        self.assertEqual(run.outcome, OUTCOME_CLEAN, run.discrepancies)


class SnapshotFaultTests(ReconBase):
    def test_incomplete_error_and_timeout_never_read_as_flat(self):
        self.acked()
        self.s.fill("e1", 75, "100")
        self.run_recon()
        for fault in (READ_INCOMPLETE, READ_ERROR):
            self.s.read.fault = fault
            run = self.run_recon()
            self.assertEqual(run.outcome, OUTCOME_BLOCKED, fault)
            self.assertEqual(self.blocking(run), {R.INCOMPLETE_BROKER_SNAPSHOT})
            self.assertFalse(run.snapshot_complete)
        self.s.read.fault = READ_HANG
        run = self.run_recon()
        self.assertEqual(run.discrepancies[-1].broker_value, "read_timeout")
        self.s.read.release.set()
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)

    def test_empty_incomplete_snapshot_with_empty_book_is_not_clean(self):
        self.s.read.fault = READ_INCOMPLETE
        self.assertEqual(self.run_recon().outcome, OUTCOME_BLOCKED)

    def test_invalid_payload_type_is_incomplete(self):
        with mock.patch.object(self.s.read, "fetch_snapshot", return_value={"orders": []}):
            run = self.run_recon()
        self.assertIn(R.INCOMPLETE_BROKER_SNAPSHOT, self.blocking(run))


class IntegrityTests(ReconBase):
    def test_emergency_stop_anchor_tamper_blocks(self):
        self.s.estop.anchor_path.write_text("{not json", encoding="utf-8")
        self.assertIn(R.ESTOP_INTEGRITY, self.blocking(self.run_recon()))

    def test_oms_event_chain_tamper_blocks(self):
        self.acked()
        with closing(sqlite3.connect(self.s.store.path)) as conn, conn:
            conn.execute("UPDATE oms_events SET payload_json='{}' WHERE seq=1")
        self.assertIn(R.OMS_EVENT_CHAIN_BROKEN, self.blocking(self.run_recon()))

    def test_audit_chain_tamper_blocks(self):
        with closing(sqlite3.connect(self.s.audit._db_path)) as conn, conn:
            conn.execute("DROP TRIGGER IF EXISTS trg_audit_no_update")
            conn.execute("UPDATE compliance_audit_events SET payload_json='{}' WHERE seq=1")
        self.assertIn(R.AUDIT_CHAIN_BROKEN, self.blocking(self.run_recon()))

    def test_reconciliation_chain_tamper_blocks_status_and_runs(self):
        self.run_recon()
        with closing(sqlite3.connect(self.s.recon_store.path)) as conn, conn:
            conn.execute("DROP TRIGGER trg_recon_runs_no_update")
            conn.execute("UPDATE recon_runs SET outcome='CLEAN', summary_json='{}' WHERE seq=1")
        self.assertIn(R.RECON_CHAIN_BROKEN, self.s.recon.status().blocking_codes)
        self.assertIn(R.RECON_CHAIN_BROKEN, self.blocking(self.run_recon()))

    def test_runs_are_append_only(self):
        self.run_recon()
        with closing(sqlite3.connect(self.s.recon_store.path)) as conn:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("DELETE FROM recon_runs")


class PersistenceAndSafetyTests(ReconBase):
    def test_runs_persist_across_restart_and_are_audited(self):
        self.acked()
        self.run_recon()
        n = len(self.s.recon_store.runs())
        s2 = self.s.rebuild()
        self.assertEqual(len(s2.recon_store.runs()), n)
        self.assertEqual(s2.recon.status().outcome, OUTCOME_CLEAN)
        audits = [e for e in self.s.audit.list_events() if e.payload.get("control") == "RECONCILIATION"]
        self.assertEqual(len(audits), n)

    def test_failed_persistence_leaves_no_partial_run(self):
        self.run_recon()
        before = len(self.s.recon_store.runs())
        path = self.s.recon_store.path
        calls = {"n": 0}

        class Flaky:
            def __init__(self):
                self.conn = sqlite3.connect(path, isolation_level=None)
                self.conn.row_factory = sqlite3.Row

            def execute(self, sql, params=()):
                if sql.startswith("INSERT INTO recon_discrepancies"):
                    calls["n"] += 1
                    raise sqlite3.OperationalError("disk I/O error")
                return self.conn.execute(sql, params)

            def close(self):
                self.conn.close()

        with mock.patch.object(self.s.recon_store, "_connect", side_effect=lambda: Flaky()):
            self.s.read.fault = READ_INCOMPLETE
            with self.assertRaises(sqlite3.OperationalError):
                self.s.recon.run(R.TRIGGER_PERIODIC)
        self.assertEqual(calls["n"], 1)
        self.assertEqual(len(self.s.recon_store.runs()), before)
        self.assertEqual(self.s.recon_store.verify_chain(), [])

    def test_service_exception_is_recorded_as_failed(self):
        with mock.patch.object(self.s.recon, "_reconcile", side_effect=RuntimeError("boom")):
            run = self.s.recon.run(R.TRIGGER_PERIODIC)
        self.assertEqual(run.outcome, OUTCOME_FAILED)
        self.assertEqual(self.s.recon.status().outcome, OUTCOME_FAILED)

    def test_reconciliation_never_writes_to_the_broker(self):
        self.acked(qty=150)
        self.s.fill("e1", 75)
        writes = len(self.s.broker_writes())
        for fault in ("OK", READ_INCOMPLETE, READ_ERROR):
            self.s.read.fault = fault
            self.run_recon()
        self.s.read.fault = "OK"
        self.s.runner.startup()
        self.s.runner.after_uncertain()
        self.assertEqual(len(self.s.broker_writes()), writes)

    def test_source_has_no_order_mutation_calls(self):
        pattern = re.compile(r"\.(submit|request_modification|request_cancellation|place_order|modify_order|cancel_order)\(")
        for name in ("reconciliation.py", "reconciliation_runner.py", "reconciliation_store.py"):
            text = (REPO / "src" / "execution" / "oms" / name).read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(text), name)


class GateIntegrationTests(ReconBase):
    def test_entries_require_fresh_clean_reconciliation(self):
        self.s.clock.advance(61)
        res = self.s.submit(entry("e1"), reconcile=False)
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("reconciliation_stale", res.reason)
        self.s.read.fault = READ_INCOMPLETE
        res = self.s.submit(entry("e2"))
        self.assertIn("reconciliation_blocked", res.reason)
        self.s.read.fault = "OK"
        self.assertEqual(self.s.submit(entry("e3")).outcome, OUTCOME_ACCEPTED)

    def test_gate_refuses_when_never_reconciled(self):
        s2 = Stack(Path(self._tmp.name) / "fresh")
        res = s2.oms.submit(entry("e1"))
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("reconciliation_not_run", res.reason)

    def test_exit_is_limited_to_the_smaller_of_oms_and_broker_positions(self):
        self.acked(qty=150)
        self.s.fill("e1", 150)
        self.run_recon()
        self.s.read.external_positions[("NFO", SYM)] = -75
        self.run_recon()
        res = self.s.submit(exit_order("x1", qty=150), reconcile=False)
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("exit_limited_by_reconciliation:75", res.reason)
        self.assertEqual(self.s.submit(exit_order("x2", qty=75), reconcile=False).outcome, OUTCOME_ACCEPTED)

    def test_estop_integrity_refuses_exits_but_cancel_still_allowed(self):
        self.acked(qty=150)
        self.s.fill("e1", 75)
        self.run_recon()
        self.s.estop.anchor_path.write_text("{not json", encoding="utf-8")
        self.run_recon()
        res = self.s.submit(exit_order("x1", qty=75), reconcile=False)
        self.assertIn("reconciliation_estop_integrity", res.reason)
        self.s.clock.advance(1)
        self.assertEqual(self.s.oms.cancel("e1").outcome, OUTCOME_ACCEPTED)


class RunnerTests(ReconBase):
    def test_startup_recovers_stranded_submission_from_broker_evidence(self):
        o = self.acked()
        with closing(sqlite3.connect(self.s.store.path)) as conn, conn:
            conn.execute("UPDATE oms_orders SET state='SUBMITTED' WHERE client_order_id='e1'")
        s2 = self.s.rebuild()
        run = s2.runner.startup()
        self.assertEqual(s2.store.get("e1").state, S.ACKED)
        self.assertEqual(s2.store.get("e1").broker_order_id, o.broker_order_id)
        self.assertEqual(len(s2.broker_writes()), 1)
        self.assertIn(run.outcome, (OUTCOME_CLEAN, OUTCOME_BLOCKED))

    def test_tick_cadence_follows_book_state(self):
        r = self.s.runner
        self.assertIsNone(r.tick())
        self.s.clock.advance(300)
        self.assertEqual(r.tick().trigger, R.TRIGGER_PERIODIC)
        self.acked()
        self.s.clock.advance(28)
        self.assertIsNone(r.tick())
        self.s.clock.advance(2)
        self.assertEqual(r.tick().trigger, R.TRIGGER_PERIODIC)

    def test_uncertain_orders_trigger_fast_polling(self):
        self.s.broker.script_submit(TIMEOUT_BEFORE_ACCEPT)
        self.s.submit(entry("e1"))
        self.s.clock.advance(5)
        self.assertEqual(self.s.runner.tick().trigger, R.TRIGGER_AFTER_UNCERTAIN)

    def test_end_of_day_flags_open_day_orders_once(self):
        self.acked()
        self.s.clock.t = self.s.clock.t.replace(hour=10, minute=1)  # 15:31 IST
        run = self.s.runner.tick()
        self.assertEqual(run.trigger, R.TRIGGER_END_OF_DAY)
        self.assertIn(R.DAY_ORDER_OPEN_AFTER_CLOSE, self.blocking(run))
        self.s.clock.advance(1)
        nxt = self.s.runner.tick()
        self.assertTrue(nxt is None or nxt.trigger != R.TRIGGER_END_OF_DAY)

    def test_resume_reruns_recovery(self):
        self.assertEqual(self.s.runner.after_resume().trigger, R.TRIGGER_AFTER_RESUME)


if __name__ == "__main__":
    unittest.main()
