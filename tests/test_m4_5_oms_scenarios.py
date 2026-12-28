"""QORVEX M4.5 L3: end-to-end OMS scenarios, crash-point recovery and a seeded soak.

Full stack in every test: OrderManagementSystem + ExecutionSafetyGate (pinned, attested synthetic
risk profile) + reconciliation + emergency stop + audit trail, against the deterministic mock
broker. Synthetic only; no network, no real broker, no market data.

Soak size: QORVEX_L3_SEEDS / QORVEX_L3_STEPS (defaults below). Failures print the seed.
"""

from __future__ import annotations

import os
import random
import sqlite3
import tempfile
import time
import unittest
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution import execution_safety as es  # noqa: E402
from src.execution.oms import reconciliation as R  # noqa: E402
from src.execution.oms import states as S  # noqa: E402
from src.execution.oms.mock_broker import (  # noqa: E402
    HANG_THEN_ACCEPT,
    RATE_LIMIT,
    REJECT,
    TIMEOUT_AFTER_ACCEPT,
    TIMEOUT_BEFORE_ACCEPT,
    TRANSPORT_AFTER_ACCEPT,
    Behaviour,
)
from src.execution.oms.reconciliation_store import OUTCOME_BLOCKED, OUTCOME_CLEAN  # noqa: E402
from src.execution.oms.service import (  # noqa: E402
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE,
    OUTCOME_REFUSED,
    OUTCOME_REJECTED,
    OUTCOME_UNCERTAIN,
)
from src.operations.db_backup import BackupError, create_backup_set, restore_backup_set, verify_backup_set  # noqa: E402
from tests.oms_fixtures import SYM, SYM2, Stack, entry, exit_order  # noqa: E402

SEEDS = int(os.environ.get("QORVEX_L3_SEEDS", "20"))
STEPS = int(os.environ.get("QORVEX_L3_STEPS", "50"))


class Crash(SystemExit):
    """Simulated process death at an injection point."""


class ScenarioBase(unittest.TestCase):
    timeout = 2.0

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.s = Stack(Path(self._tmp.name), timeout=self.timeout)
        self.s.runner.startup()

    def tearDown(self) -> None:
        self.s.broker.release.set()
        self.s.read.release.set()
        self._tmp.cleanup()

    def ok(self, res, outcome=OUTCOME_ACCEPTED):
        self.assertEqual(res.outcome, outcome, res)
        return res.order

    def settle(self) -> object:
        for o in self.s.store.list_orders(S.OPEN_STATES):
            self.s.oms.sync_order(o.client_order_id)
        self.s.clock.advance(1)
        return self.s.recon.run(R.TRIGGER_PERIODIC)

    def submits_per_tag(self) -> Counter:
        return Counter(c[1] for c in self.s.broker.calls if c[0] == "submit")


class S01SuccessfulLifecycle(ScenarioBase):
    def test_entry_fill_exit_fill_flat_and_audited(self):
        e = self.ok(self.s.submit(entry("e1")))
        self.s.fill("e1", 75, "100")
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.assertEqual(self.s.store.get("e1").state, S.FILLED)
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)
        self.ok(self.s.submit(exit_order("x1")))
        self.s.fill("x1", 75, "104")
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 0)
        self.s.assert_consistent(self)
        decisions = [
            ev.payload for ev in self.s.audit.list_events(event_type="COMPLIANCE_DECISION")
            if ev.payload.get("control") == "PRE_TRADE_SAFETY"
        ]
        self.assertEqual([(d["intent"], d["allowed"]) for d in decisions], [("ENTRY", True), ("EXIT", True)])
        self.assertEqual(self.submits_per_tag()[e.broker_tag], 1)


class S02RejectedOrders(ScenarioBase):
    def test_broker_and_exchange_rejections_leave_no_position(self):
        self.s.broker.script_submit(Behaviour(REJECT, "RMS:insufficient funds"))
        self.ok(self.s.submit(entry("e1")), OUTCOME_REJECTED)
        self.ok(self.s.submit(entry("e2")))
        self.s.broker.exchange_reject(self.s.store.get("e2").broker_order_id, "exchange: price band")
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.assertEqual({self.s.store.get(c).state for c in ("e1", "e2")}, {S.REJECTED})
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 0)
        self.assertEqual(self.s.store.trades(), [])
        self.s.assert_consistent(self)


class S03PartialFills(ScenarioBase):
    def test_partials_accumulate_with_vwap(self):
        self.ok(self.s.submit(entry("e1", qty=150)))
        self.s.fill("e1", 75, "100")
        self.s.oms.sync_order("e1")
        self.assertEqual(self.s.store.get("e1").state, S.PARTIAL)
        self.s.fill("e1", 75, "102")
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        o = self.s.store.get("e1")
        self.assertEqual((o.state, o.filled_qty, o.average_price), (S.FILLED, 150, Decimal("101.0000")))
        self.s.assert_consistent(self)


class S04DuplicateResponses(ScenarioBase):
    def test_replays_and_repeated_trades_never_double_count(self):
        e = self.ok(self.s.submit(entry("e1")))
        self.assertEqual(self.s.submit(entry("e1")).outcome, OUTCOME_DUPLICATE)
        self.s.fill("e1", 75, "100")
        for _ in range(3):
            self.s.oms.sync_order("e1")
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)
        self.s.read.duplicate_trades = True
        run = self.settle()
        self.assertIn(R.DUPLICATE_BROKER_TRADE, run.blocking_codes)
        self.assertEqual(self.s.store.position("NFO", SYM).net_qty, 75)
        self.assertEqual(self.submits_per_tag()[e.broker_tag], 1)


class S05DelayedResponses(ScenarioBase):
    timeout = 0.3

    def test_late_ack_is_evidence_only_and_reconciliation_recovers(self):
        self.s.broker.script_submit(HANG_THEN_ACCEPT)
        res = self.s.submit(entry("e1"))
        self.assertEqual(res.outcome, OUTCOME_UNCERTAIN)
        self.assertEqual(res.reason, "deadline_exceeded")
        self.s.broker.release.set()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not any(
            ev.event_type == "LATE_BROKER_RESPONSE" for ev in self.s.store.events("e1")
        ):
            time.sleep(0.02)
        self.assertEqual(self.s.store.get("e1").state, S.UNCERTAIN)
        self.assertTrue(any(ev.event_type == "LATE_BROKER_RESPONSE" for ev in self.s.store.events("e1")))
        self.assertEqual(self.s.submit(entry("e2")).outcome, OUTCOME_REFUSED)
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.assertEqual(self.s.store.get("e1").state, S.ACKED)
        self.assertEqual(sum(self.submits_per_tag().values()), 1)


class S06UncertainStates(ScenarioBase):
    def test_every_ambiguous_outcome_blocks_entries_until_resolved(self):
        for i, kind in enumerate((TIMEOUT_BEFORE_ACCEPT, TIMEOUT_AFTER_ACCEPT, TRANSPORT_AFTER_ACCEPT)):
            cid = f"u{i}"
            self.s.broker.script_submit(kind)
            self.assertEqual(self.s.submit(entry(cid)).outcome, OUTCOME_UNCERTAIN, kind)
            blocked = self.s.submit(entry(f"{cid}b"))
            self.assertEqual(blocked.outcome, OUTCOME_REFUSED)
            run = self.settle()
            o = self.s.store.get(cid)
            if kind == TIMEOUT_BEFORE_ACCEPT:
                self.assertEqual(run.outcome, OUTCOME_BLOCKED)
                self.ok(self.s.oms.resolve_not_at_broker(cid, operator="owner", reason="absent"), OUTCOME_REJECTED)
            else:
                self.assertEqual(o.state, S.ACKED)
                self.s.clock.advance(1)
                self.s.oms.cancel(cid)
            self.assertEqual(self.settle().outcome, OUTCOME_CLEAN, kind)
        self.assertTrue(all(v == 1 for v in self.submits_per_tag().values()))


class S07CancellationFailures(ScenarioBase):
    def test_rejected_timed_out_and_racing_cancels(self):
        self.ok(self.s.submit(entry("e1", qty=150)))
        self.s.broker.script_cancel(Behaviour(REJECT, "cancel rejected"))
        self.s.clock.advance(1)
        self.assertEqual(self.s.oms.cancel("e1").outcome, OUTCOME_REJECTED)
        self.assertEqual(self.s.store.get("e1").state, S.ACKED)
        self.s.broker.script_cancel(TIMEOUT_BEFORE_ACCEPT)
        self.s.clock.advance(1)
        self.assertEqual(self.s.oms.cancel("e1").outcome, OUTCOME_UNCERTAIN)
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.assertEqual(self.s.store.get("e1").state, S.ACKED)
        self.s.fill("e1", 150, "100")
        self.s.clock.advance(1)
        res = self.s.oms.cancel("e1")
        self.assertEqual(self.s.store.get("e1").state, S.FILLED, res)
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)
        self.s.assert_consistent(self)

    def test_cancel_racing_unsynced_exchange_rejection_ends_rejected(self):
        self.ok(self.s.submit(entry("e1")))
        self.s.broker.exchange_reject(self.s.store.get("e1").broker_order_id, "exchange: price band")
        self.s.clock.advance(1)
        self.assertEqual(self.s.oms.cancel("e1").outcome, OUTCOME_REJECTED)
        self.assertEqual(self.s.store.get("e1").state, S.REJECTED)
        self.assertEqual(self.settle().outcome, OUTCOME_CLEAN)


class S08ReconciliationDiscrepancies(ScenarioBase):
    def test_discrepancy_blocks_entries_and_clears_only_by_clean_run(self):
        self.s.read.external_positions[("NFO", SYM2)] = 75
        self.s.clock.advance(1)
        self.assertEqual(self.s.recon.run(R.TRIGGER_PERIODIC).outcome, OUTCOME_BLOCKED)
        res = self.s.submit(entry("e1"))
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertIn("UNMANAGED_BROKER_POSITION", res.reason)
        self.s.read.external_positions.clear()
        self.assertIn("reconciliation_blocked", self.s.oms.submit(entry("e2")).reason)
        self.assertEqual(self.s.broker_writes(), [])
        self.ok(self.s.submit(entry("e3")))
        self.assertEqual(self.s.recon.status().outcome, OUTCOME_CLEAN)


class S09RiskLimitBreaches(ScenarioBase):
    def test_limits_refuse_through_the_full_stack(self):
        res = self.s.submit(entry("big", qty=300))
        self.assertIn("per_trade_risk_exceeded", res.reason)
        self.ok(self.s.submit(entry("e1")))
        self.assertIn("max_open_positions_reached", self.s.submit(entry("e2", symbol=SYM2)).reason)
        self.s.pnl.loss = Decimal("3000")
        self.assertIn("daily_loss_ceiling_reached", self.s.submit(entry("e3", symbol=SYM2)).reason)
        self.s.pnl.loss = Decimal("0")
        self.s.fill("e1", 75)
        self.settle()
        for cid in ("e4", "e5"):
            self.ok(self.s.submit(entry(cid)))
            self.s.fill(cid, 75)
            self.settle()
        self.assertIn("max_trades_per_day_reached", self.s.submit(entry("e6")).reason)
        self.s.margin.available = Decimal("10")
        self.assertEqual(self.s.submit(entry("e7")).outcome, OUTCOME_REFUSED)
        self.assertEqual(len(self.s.broker_writes()), 3)


class S10StaleMarketData(ScenarioBase):
    def test_stale_inputs_refuse_entries(self):
        self.s.market.quotes[SYM] = es.QuoteSnapshot(
            Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, self.s.clock() - timedelta(seconds=60), "MOCK_OFFLINE"
        )
        self.assertIn("quote_stale", self.s.submit(entry("e1")).reason)
        del self.s.market.quotes[SYM]
        self.s.market.underlying_age = 500
        self.assertIn("underlying_data_stale", self.s.submit(entry("e2")).reason)
        self.s.market.underlying_age = None
        self.assertIn("underlying_data_missing", self.s.submit(entry("e3")).reason)
        self.s.margin.age = 500
        self.s.market.underlying_age = 5
        self.assertIn("margin_stale", self.s.submit(entry("e4")).reason)
        self.assertEqual(self.s.broker_writes(), [])


class S11EmergencyStop(ScenarioBase):
    def test_stop_blocks_entries_allows_risk_reduction_and_survives_restart(self):
        self.ok(self.s.submit(entry("e1", qty=150)))
        self.s.fill("e1", 75)
        self.settle()
        self.s.estop.activate_stop(actor="owner", reason="scenario", correlation_id="s11")
        self.assertEqual(self.s.submit(entry("e2", symbol=SYM2)).outcome, OUTCOME_REFUSED)
        self.s.clock.advance(1)
        self.ok(self.s.oms.cancel("e1"))
        self.ok(self.s.submit(exit_order("x1", qty=75)))
        s2 = self.s.rebuild()
        s2.runner.startup()
        self.assertEqual(s2.submit(entry("e3", symbol=SYM2)).outcome, OUTCOME_REFUSED)
        with self.assertRaises(Exception):
            s2.estop.authorize_recovery(actor="bot", actor_type="SYSTEM", reason="x", correlation_id="r")
        s2.estop.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="reviewed", correlation_id="r2")
        s2.fill("x1", 75)
        s2.runner.after_uncertain()
        self.ok(s2.submit(entry("e4", symbol=SYM2)))


class S12DatabaseFailures(ScenarioBase):
    def test_oms_write_failure_after_broker_ack_fails_closed_and_recovers(self):
        real_apply = self.s.store.apply

        def failing(cid, *, to_state, **kw):
            if to_state == S.ACKED:
                raise sqlite3.OperationalError("disk I/O error")
            return real_apply(cid, to_state=to_state, **kw)

        with mock.patch.object(self.s.store, "apply", side_effect=failing):
            with self.assertRaises(sqlite3.OperationalError):
                self.s.submit(entry("e1"))
        self.assertEqual(self.s.store.get("e1").state, S.SUBMITTED)
        self.assertEqual(self.s.oms.submit(entry("e2")).outcome, OUTCOME_REFUSED)
        s2 = self.s.rebuild()
        s2.runner.startup()
        self.assertEqual(s2.store.get("e1").state, S.ACKED)
        self.assertEqual(sum(self.submits_per_tag().values()), 1)

    def test_audit_store_failure_refuses_entries(self):
        with mock.patch.object(self.s.audit, "append_event", side_effect=sqlite3.OperationalError("locked")):
            res = self.s.oms.submit(entry("e1"))
        self.assertEqual(res.outcome, OUTCOME_REFUSED)
        self.assertEqual(self.s.broker_writes(), [])

    def test_reconciliation_store_failure_refuses_entries(self):
        self.s.clock.advance(120)
        with mock.patch.object(self.s.recon_store, "append", side_effect=sqlite3.OperationalError("disk full")):
            with self.assertRaises(sqlite3.OperationalError):
                self.s.runner.ensure_fresh_for_admission()
            res = self.s.oms.submit(entry("e1"))
        self.assertIn("reconciliation_stale", res.reason)
        self.assertEqual(self.s.broker_writes(), [])


class S13InterruptedOperations(ScenarioBase):
    """Crash points P1-P5: the process dies; a new process recovers from persisted state only."""

    def recover(self) -> Stack:
        s2 = self.s.rebuild()
        s2.runner.startup()
        return s2

    def check_invariants(self, s2: Stack) -> None:
        self.assertEqual(s2.store.list_orders([S.AUTHORISED, S.SUBMITTED]), [])
        self.assertTrue(all(v <= 1 for v in self.submits_per_tag().values()))
        local = {(p.exchange, p.tradingsymbol): p.net_qty for p in s2.store.positions() if p.net_qty}
        self.assertEqual(local, {k: v for k, v in s2.broker.net_positions().items() if v})
        self.assertEqual(s2.store.verify_event_chain(), [])

    def test_p1_after_authorised_insert(self):
        real_apply = self.s.store.apply

        def die(cid, *, to_state, **kw):
            if to_state == S.SUBMITTED:
                raise Crash()
            return real_apply(cid, to_state=to_state, **kw)

        with mock.patch.object(self.s.store, "apply", side_effect=die), self.assertRaises(Crash):
            self.s.submit(entry("e1"))
        s2 = self.recover()
        self.assertEqual(s2.store.get("e1").state, S.EXPIRED)
        self.assertEqual(s2.broker_writes(), [])
        self.check_invariants(s2)

    def test_p2_after_submitted_write_ahead(self):
        with mock.patch.object(self.s.oms, "_call", side_effect=Crash()), self.assertRaises(Crash):
            self.s.submit(entry("e1"))
        s2 = self.recover()
        self.assertEqual(s2.store.get("e1").state, S.UNCERTAIN)
        self.assertIn(R.LOCAL_ORDER_MISSING_FROM_BROKER, s2.recon.status().blocking_codes)
        self.ok(s2.oms.resolve_not_at_broker("e1", operator="owner", reason="absent"), OUTCOME_REJECTED)
        self.assertEqual(s2.broker_writes(), [])
        self.check_invariants(s2)

    def test_p3_inside_broker_call(self):
        def accept_then_die(label, cid, fn):
            fn()
            raise Crash()

        with mock.patch.object(self.s.oms, "_call", side_effect=accept_then_die), self.assertRaises(Crash):
            self.s.submit(entry("e1"))
        s2 = self.recover()
        self.assertEqual(s2.store.get("e1").state, S.ACKED)
        self.assertEqual(s2.recon.status().outcome, OUTCOME_CLEAN)
        self.check_invariants(s2)

    def test_p4_after_ack_before_state_update(self):
        with mock.patch.object(self.s.oms, "_settle_submit", side_effect=Crash()), self.assertRaises(Crash):
            self.s.submit(entry("e1"))
        self.s.broker.fill(self.s.broker.order_id_for_tag(self.s.store.get("e1").broker_tag), 75, "100")
        s2 = self.recover()
        self.assertEqual(s2.store.get("e1").state, S.FILLED)
        self.check_invariants(s2)

    def test_p5_mid_sync_before_trade_insert(self):
        self.ok(self.s.submit(entry("e1")))
        self.s.fill("e1", 75, "100")
        real_apply = self.s.store.apply

        def die(cid, *, trades=None, **kw):
            if trades:
                raise Crash()
            return real_apply(cid, trades=trades, **kw)

        with mock.patch.object(self.s.store, "apply", side_effect=die), self.assertRaises(Crash):
            self.s.oms.sync_order("e1")
        self.assertEqual(self.s.store.trades("e1"), [])
        s2 = self.recover()
        self.assertEqual(len(s2.store.trades("e1")), 1)
        self.assertEqual(s2.store.position("NFO", SYM).net_qty, 75)
        self.check_invariants(s2)


STORES = ("audit", "estop", "oms", "rate", "reconciliation", "decisions")


def store_paths(directory: Path) -> dict[str, Path]:
    return {name: Path(directory) / f"{name}.sqlite" for name in STORES}


def anchor_paths(directory: Path) -> dict[str, Path]:
    return {"estop_anchor": Path(directory) / "estop.sqlite.anchor.json"}


class BackupRestoreRecovery(ScenarioBase):
    """Disposable-directory backup and restore of every operational store, then fail-closed recovery."""

    def backup(self, name: str = "bk") -> Path:
        dest = Path(self._tmp.name) / f"backup_{name}"
        create_backup_set(store_paths(self.s.dir), dest, plain_files=anchor_paths(self.s.dir), clock=self.s.clock)
        return dest

    def restore(self, backup: Path, name: str) -> Stack:
        target = Path(self._tmp.name) / name
        result = restore_backup_set(backup, {**store_paths(target), **anchor_paths(target)})
        self.assertTrue(all(v == "restored" for v in result.values()), result)
        s2 = Stack(target, clock=self.s.clock, broker=self.s.broker)
        s2.runner.startup()
        return s2

    def test_current_backup_restores_to_identical_clean_state(self):
        self.ok(self.s.submit(entry("e1")))
        self.s.fill("e1", 75, "100")
        self.settle()
        bk = self.backup()
        self.assertEqual(verify_backup_set(bk), [])
        s2 = self.restore(bk, "restored")
        self.assertEqual(s2.recon.status().outcome, OUTCOME_CLEAN)
        s2.assert_consistent(self)
        self.assertEqual(s2.store.position("NFO", SYM).net_qty, 75)
        self.assertFalse(s2.estop.read_state().stopped)

    def test_stale_backup_is_detected_and_blocks_entries(self):
        bk = self.backup()
        self.ok(self.s.submit(entry("e1")))
        self.s.fill("e1", 75, "100")
        self.settle()
        s2 = self.restore(bk, "stale")
        status = s2.recon.status()
        self.assertEqual(status.outcome, OUTCOME_BLOCKED)
        self.assertIn(R.UNKNOWN_QORVEX_TAGGED_ORDER, status.blocking_codes)
        writes = len(s2.broker_writes())
        self.assertEqual(s2.submit(entry("e2", symbol=SYM2)).outcome, OUTCOME_REFUSED)
        self.assertEqual(len(s2.broker_writes()), writes)

    def test_tampered_or_incomplete_backup_is_refused(self):
        self.ok(self.s.submit(entry("e1")))
        bk = self.backup()
        with (bk / "oms.sqlite").open("r+b") as fh:
            fh.seek(200)
            fh.write(b"\x00\xff")
        self.assertIn("sha256_mismatch:oms", verify_backup_set(bk))
        with self.assertRaises(BackupError):
            restore_backup_set(bk, store_paths(Path(self._tmp.name) / "t1"))
        (bk / "manifest.json").unlink()
        self.assertEqual(verify_backup_set(bk), ["manifest_missing_or_invalid"])

    def test_restore_never_overwrites_and_backup_never_mixes(self):
        bk = self.backup()
        with self.assertRaises(BackupError) as ctx:
            restore_backup_set(bk, store_paths(self.s.dir))
        self.assertIn("restore_target_exists", str(ctx.exception))
        self.assertEqual(self.s.store.verify_event_chain(), [])
        with self.assertRaises(BackupError):
            create_backup_set(store_paths(self.s.dir), bk)

    def test_corrupt_source_is_not_backed_up(self):
        bad = Path(self._tmp.name) / "bad.sqlite"
        bad.write_bytes(b"not a database" * 100)
        with self.assertRaises(BackupError) as ctx:
            create_backup_set({"bad": bad}, Path(self._tmp.name) / "bk_bad")
        self.assertIn("source_integrity_failed:bad", str(ctx.exception))


class L3SeededSoak(unittest.TestCase):
    """Seeded random action sequences over the full stack with invariants checked after every step."""

    ACTIONS = (
        "entry", "entry", "exit", "modify", "cancel", "fill_part", "fill_full", "reject", "expire",
        "fault", "estop", "restart", "recon", "sync", "resolve", "advance", "replay",
    )

    def test_soak(self):
        started = time.monotonic()
        for seed in range(SEEDS):
            with self.subTest(seed=seed):
                self._run_seed(seed)
        print(f"\nL3 soak: {SEEDS} seeds x {STEPS} steps in {time.monotonic() - started:.1f}s")

    def _run_seed(self, seed: int) -> None:
        rng = random.Random(seed)
        self._requests = []
        with tempfile.TemporaryDirectory() as tmp:
            s = Stack(Path(tmp), timeout=0.2)
            s.runner.startup()
            terminal: dict[str, str] = {}
            n = 0
            try:
                for step in range(STEPS):
                    action = rng.choice(self.ACTIONS)
                    s, n = self._apply(s, rng, action, n)
                    self._invariants(s, terminal, seed, step, action)
                self._drain(s)
                local = {(p.exchange, p.tradingsymbol): p.net_qty for p in s.store.positions() if p.net_qty}
                self.assertEqual(local, {k: v for k, v in s.broker.net_positions().items() if v}, f"seed={seed}")
                self.assertEqual(s.store.verify_event_chain(), [], f"seed={seed}")
                self.assertEqual(s.recon_store.verify_chain(), [], f"seed={seed}")
                self.assertTrue(s.audit.verify_integrity().valid, f"seed={seed}")
            finally:
                s.broker.release.set()
                s.read.release.set()

    def _open_broker(self, s: Stack, rng: random.Random):
        ids = [o.broker_order_id for o in s.store.list_orders(S.OPEN_STATES) if o.broker_order_id]
        ids = [i for i in ids if i in s.broker.order_ids()]
        live = [i for i in ids if s.broker.fetch_order_history(i)[-1].status not in ("COMPLETE", "REJECTED", "CANCELLED")]
        return rng.choice(live) if live else None

    def _apply(self, s: Stack, rng: random.Random, action: str, n: int):
        s.clock.advance(rng.choice((1, 2, 5)))
        if action == "entry":
            n += 1
            req = entry(f"e{n}", qty=rng.choice((75, 150)), symbol=rng.choice((SYM, SYM2)))
            self._requests.append(req)
            s.runner.ensure_fresh_for_admission()
            s.oms.submit(req)
        elif action == "replay":
            if self._requests:
                req = rng.choice(self._requests)
                existed = s.store.get(req.client_order_id) is not None
                res = s.oms.submit(req)
                if existed and res.outcome != OUTCOME_DUPLICATE:
                    self.fail(f"replay of {req.client_order_id} was not idempotent: {res}")
        elif action == "exit":
            held = [p for p in s.store.positions() if p.net_qty > 0]
            if held:
                p = rng.choice(held)
                n += 1
                req = exit_order(f"x{n}", symbol=p.tradingsymbol, qty=75)
                self._requests.append(req)
                s.oms.submit(req)
        elif action == "modify":
            working = [o for o in s.store.list_orders([S.ACKED, S.PARTIAL])]
            if working:
                o = rng.choice(working)
                s.oms.modify(o.client_order_id, price=Decimal(rng.choice(("99.50", "100.50", "101.00"))))
        elif action == "cancel":
            opn = s.store.list_orders(S.OPEN_STATES)
            if opn:
                s.oms.cancel(rng.choice(opn).client_order_id)
        elif action in ("fill_part", "fill_full"):
            oid = self._open_broker(s, rng)
            if oid:
                st = s.broker.fetch_order_history(oid)[-1]
                remaining = st.quantity - st.filled_quantity
                qty = remaining if action == "fill_full" or remaining <= 75 else 75
                s.broker.fill(oid, qty, rng.choice(("99.90", "100.00", "100.10")))
        elif action == "reject":
            oid = self._open_broker(s, rng)
            if oid and s.broker.fetch_order_history(oid)[-1].filled_quantity == 0:
                s.broker.exchange_reject(oid, "synthetic exchange reject")
        elif action == "expire":
            oid = self._open_broker(s, rng)
            if oid:
                s.broker.expire(oid)
        elif action == "fault":
            s.broker.script_submit(rng.choice((REJECT, RATE_LIMIT, TIMEOUT_BEFORE_ACCEPT, TIMEOUT_AFTER_ACCEPT,
                                               TRANSPORT_AFTER_ACCEPT)))
        elif action == "estop":
            if s.estop.read_state().stopped:
                s.estop.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="soak", correlation_id="r")
            else:
                s.estop.activate_stop(actor="owner", reason="soak", correlation_id="s")
        elif action == "restart":
            s = s.rebuild()
            s.runner.startup()
        elif action == "recon":
            s.runner.tick()
        elif action == "sync":
            opn = s.store.list_orders(S.OPEN_STATES)
            if opn:
                s.oms.sync_order(rng.choice(opn).client_order_id)
        elif action == "resolve":
            for o in s.store.list_orders([S.UNCERTAIN]):
                s.oms.resolve_not_at_broker(o.client_order_id, operator="owner", reason="soak")
        return s, n

    def _invariants(self, s: Stack, terminal: dict[str, str], seed: int, step: int, action: str) -> None:
        ctx = f"seed={seed} step={step} action={action}"
        signed: dict[tuple[str, str], int] = {}
        for t in s.store.trades():
            key = (t.exchange, t.tradingsymbol)
            signed[key] = signed.get(key, 0) + (int(t.quantity) if t.transaction_type == "BUY" else -int(t.quantity))
        positions = {(p.exchange, p.tradingsymbol): p.net_qty for p in s.store.positions()}
        for key in set(signed) | set(positions):
            self.assertEqual(positions.get(key, 0), signed.get(key, 0), f"I1 fills-only positions {ctx}")
        for o in s.store.list_orders():
            self.assertLessEqual(o.filled_qty, o.quantity, f"overfill {ctx}")
            if o.client_order_id in terminal:
                self.assertEqual(o.state, terminal[o.client_order_id], f"I2 terminal immutability {ctx}")
            elif o.is_terminal:
                terminal[o.client_order_id] = o.state
        per_tag = Counter(c[1] for c in s.broker.calls if c[0] == "submit")
        self.assertTrue(all(v == 1 for v in per_tag.values()), f"I3 no resubmission {ctx}")

    def _drain(self, s: Stack) -> None:
        if s.estop.read_state().stopped:
            s.estop.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="drain", correlation_id="d")
        for _ in range(3):
            for o in s.store.list_orders(S.OPEN_STATES):
                if o.broker_order_id and o.broker_order_id in s.broker.order_ids():
                    st = s.broker.fetch_order_history(o.broker_order_id)[-1]
                    if st.status not in ("COMPLETE", "REJECTED", "CANCELLED"):
                        s.broker.expire(o.broker_order_id)
            s.clock.advance(1)
            for o in s.store.list_orders(S.OPEN_STATES):
                s.oms.sync_order(o.client_order_id)
            s.runner.after_uncertain()
            for o in s.store.list_orders([S.UNCERTAIN, S.SUBMITTED]):
                s.oms.resolve_not_at_broker(o.client_order_id, operator="owner", reason="drain")


if __name__ == "__main__":
    unittest.main()
