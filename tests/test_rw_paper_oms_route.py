"""PAPER execution unified through the OMS (remaining-work programme, Phase 2).

Synthetic only: pipeline decision -> OMS + ExecutionSafetyGate + rate limiter + reconciliation ->
persistent PAPER venue -> ledger projection at the OMS fill price. No network, no broker, no real data.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from src.compliance.audit_trail import AuditTrailStore
from src.compliance.emergency_stop import EmergencyStopController
from src.execution import execution_safety as es
from src.execution import gates as exec_gates
from src.execution.oms import states as S
from src.execution.oms.broker import BrokerOrderPayload, BrokerRejectedError
from src.execution.oms.mock_broker import REJECT
from src.execution.oms.model import OrderRequest
from src.execution.oms.paper_route import (
    REASON_OMS_REFUSED,
    REASON_PROJECTION_INCONSISTENT,
    OmsPaperRoute,
    entry_client_order_id,
)
from src.execution.oms.paper_venue import PaperVenueBroker
from src.operational_risk import option_sizing as sz
from src.options_engine import engine as eng
from src.options_engine import pipeline as pl
from src.options_paper.service import EXIT_PENDING, EXIT_STOP_PREMIUM, EXIT_TARGET_PREMIUM, OptionsPaperService, TargetInput
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from tests import isolation
from tests.test_m4_3_risk_safety import KEY, Clock, attest, write_desk_config
from tests.test_options_engine import BULL, EXPIRY_NEAR, NOW, SPOT, _bars, _quote
from tests.test_options_pipeline import TEST_BOUNDS, TEST_COSTS, TEST_MAX_STOP_AGE, TEST_SETTINGS, _stop


def setUpModule():
    isolation.install()


CONTRACT = sz.ContractMetadata(
    symbol="NIFTY30JAN22100CE", underlying="NIFTY", option_type="CE", expiry=EXPIRY_NEAR, strike=Decimal("22100"),
    lot_size=10, multiplier=Decimal("1"), tick_size=Decimal("0.05"), as_of=NOW - timedelta(days=1),
)
PROFILE = dict(per_trade_risk="1000", daily_loss_ceiling="3000", max_trades_per_day=3, max_open_positions=1,
               max_exposure="100000", max_spread_pct="2", min_volume=100, max_quote_age_seconds=10)


def _desk_config(path: Path) -> None:
    from src.desk_ops.config import paper_live_data_config
    from src.desk_ops.risk_profile import desk_config_to_profile_dict

    base = desk_config_to_profile_dict(paper_live_data_config())
    overrides = {k: PROFILE[k] for k in PROFILE if k in base}
    risk = base.get("risk_settings")
    if isinstance(risk, dict):
        overrides["risk_settings"] = {**risk, **{k: v for k, v in PROFILE.items() if k in risk}}
    overrides["max_quote_age_seconds"] = 3600
    overrides["max_underlying_age_seconds"] = 86400  # synthetic bars end hours before NOW
    overrides["max_collector_evidence_age_seconds"] = 86400
    write_desk_config(path, **overrides)


class Desk:
    """Route + ledger over one directory; ``rebuild()`` simulates a process restart."""

    def __init__(self, directory: Path, clock: Clock | None = None) -> None:
        self.dir = directory
        self.clock = clock or Clock()
        if clock is None:
            self.clock.t = NOW
        cfg = directory / "desk_config.json"
        if not cfg.exists():
            _desk_config(cfg)
        self.audit = AuditTrailStore(directory / "audit.sqlite")
        self.estop = EmergencyStopController(directory / "estop.sqlite", audit_store=self.audit)
        profile = es.PinnedRiskProfile(cfg, attestation=attest(cfg), attestation_key=KEY)
        self.repo = SqliteOptionsPaperRepository(directory / "paper.sqlite")
        self.ledger = OptionsPaperService(self.repo)
        self.route = OmsPaperRoute(directory=directory / "oms", risk_profile=profile, emergency_stop=self.estop,
                                   audit_store=self.audit, clock=self.clock, broker_call_timeout_seconds=2.0)
        self.route.attach(self.ledger)
        self.route.start()

    def rebuild(self) -> "Desk":
        self.repo.close()
        return Desk(self.dir, self.clock)

    def run(self, *, bid="50.00", ask="50.10", stop="45", target=None, closes=BULL):
        chain = [eng.ChainRow(CONTRACT, _quote(CONTRACT, bid, ask))]
        return pl.run_workflow(
            bars=_bars(closes), chain=chain, spot=SPOT, now=self.clock(), ledger=self.ledger,
            stop=_stop(CONTRACT.symbol, price=stop, set_at=self.clock()),
            target=None if target is None else TargetInput(Decimal(target), "SYNTHETIC_TEST"),
            max_stop_age_seconds=TEST_MAX_STOP_AGE, settings=TEST_SETTINGS, bounds=TEST_BOUNDS,
            cost_per_lot=TEST_COSTS, risk_profile_id="rw-test", risk_profile_approved_at=NOW.isoformat(),
            execution_route=self.route,
        )

    def mark(self, price: str, seconds: int = 60):
        self.clock.advance(seconds)
        return self.ledger.mark(Decimal(price), self.clock())

    def close(self) -> None:
        self.repo.close()


class _Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.desk = Desk(Path(self._tmp.name))

    def tearDown(self):
        self.desk.close()
        self._tmp.cleanup()

    def admit(self, **kw):
        t = self.desk.run(**kw)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, f"{t.reason_code}: {t.reason_detail}")
        return t


class EntryLifecycleTests(_Base):
    def test_entry_is_one_oms_order_filled_by_paper_venue_and_projected(self):
        t = self.admit()
        route, ledger = self.desk.route, self.desk.ledger
        order = route.store.get(entry_client_order_id(t.trace_id))
        self.assertEqual(order.state, S.FILLED)
        self.assertTrue(order.broker_order_id.startswith("PAPER"))
        trade = ledger.repo.get_trade(t.paper_trade_id)
        self.assertEqual(trade["execution"]["entry_client_order_id"], order.client_order_id)
        self.assertEqual(Decimal(trade["entry_premium"]), Decimal(str(order.average_price)).quantize(Decimal("0.01")))
        self.assertEqual(int(trade["quantity"]), order.filled_qty)
        self.assertEqual({p.tradingsymbol: p.net_qty for p in route.store.positions() if p.net_qty},
                         {CONTRACT.symbol: order.filled_qty})
        self.assertEqual(route.venue.net_positions(), {("NFO", CONTRACT.symbol): order.filled_qty})
        self.assertEqual(route.projection_issues(), [])
        self.assertIn("OMS", t.reason_detail)

    def test_entry_price_is_mid_rounded_up_to_tick(self):
        t = self.admit(bid="50.00", ask="50.10")
        self.assertEqual(self.desk.ledger.open.entry_premium, Decimal("50.05"))
        self.desk.close()
        self._tmp2 = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.desk = Desk(Path(self._tmp2.name))
        self.admit(bid="50.00", ask="50.05")  # mid 50.025 -> 50.05
        self.assertEqual(self.desk.ledger.open.entry_premium, Decimal("50.05"))
        del t

    def test_pre_trade_gate_and_audit_record_the_admission(self):
        t = self.admit()
        events = self.desk.audit.list_events() if hasattr(self.desk.audit, "list_events") else None
        with closing(sqlite3.connect(self.desk.dir / "audit.sqlite")) as conn:
            blob = " ".join(r[0] for r in conn.execute("SELECT payload_json FROM audit_events").fetchall()) \
                if events is None else str(events)
        self.assertIn("PRE_TRADE_SAFETY", blob)
        self.assertIn(entry_client_order_id(t.trace_id), blob + str(events))
        self.assertTrue(self.desk.audit.verify_integrity().valid)

    def test_duplicate_decision_creates_no_second_order(self):
        t1 = self.admit()
        t2 = self.desk.run()
        self.assertEqual(t2.status, pl.STATUS_DUPLICATE)
        self.assertEqual(len(self.desk.route.store.list_orders()), 1)
        self.assertEqual(t1.trace_id, t2.trace_id)

    def test_emergency_stop_blocks_entry_without_ledger_trade(self):
        self.desk.estop.activate_stop(actor="owner", reason="synthetic", correlation_id="rw-estop")
        t = self.desk.run()
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, REASON_OMS_REFUSED)
        self.assertIsNone(self.desk.ledger.open)
        self.assertEqual(self.desk.route.store.positions(), [] if not self.desk.route.store.positions() else
                         [p for p in self.desk.route.store.positions() if p.net_qty == 0])

    def test_reconciliation_mismatch_blocks_entry(self):
        self.desk.route.read_port.external_positions[("NFO", CONTRACT.symbol)] = 10
        self.desk.route.runner.startup()
        t = self.desk.run()
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertIn("reconciliation", t.reason_detail)
        self.assertEqual(self.desk.ledger.repo.list_trades(), [])

    def test_unprojected_oms_position_blocks_new_entries(self):
        req = OrderRequest(client_order_id="manual-1", intent="ENTRY", exchange="NFO",
                           tradingsymbol=CONTRACT.symbol, side="BUY", quantity=10, order_type="LIMIT",
                           price=Decimal("50.05"), lot_size=10,
                           metadata={"decision_id": "manual-dec", "stop_loss_price": "45",
                                     "stop_loss_observed_at": self.desk.clock().isoformat()})
        self.desk.route.market.observe(
            es.InstrumentSpec("NFO", CONTRACT.symbol, 10, Decimal("0.05"), None, EXPIRY_NEAR),
            es.QuoteSnapshot(Decimal("50"), Decimal("50.10"), Decimal("50.05"), 5000, self.desk.clock(), "PAPER_SIMULATION"),
            self.desk.clock(),
            underlying_price=SPOT,
        )
        self.desk.route.oms.submit(req)
        self.desk.route.oms.sync_order("manual-1")
        self.assertTrue(self.desk.route.projection_issues())
        t = self.desk.run()
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, REASON_PROJECTION_INCONSISTENT)


class ExitLifecycleTests(_Base):
    def test_stop_exit_goes_through_oms_and_closes_at_fill(self):
        t = self.admit()
        res = self.desk.mark("44.97")  # below stop 45 -> exit limit floors to 44.95
        self.assertIsNotNone(res)
        self.assertEqual(res.exit_reason, EXIT_STOP_PREMIUM)
        self.assertEqual(res.exit_premium, Decimal("44.95"))
        route = self.desk.route
        self.assertEqual([p for p in route.store.positions() if p.net_qty], [])
        self.assertEqual({k: v for k, v in route.venue.net_positions().items() if v}, {})
        trade = self.desk.ledger.repo.get_trade(t.paper_trade_id)
        xo = route.store.get(trade["exit_execution"]["exit_client_order_id"])
        self.assertEqual(xo.state, S.FILLED)
        self.assertEqual(xo.intent, "EXIT")
        self.assertEqual(route.projection_issues(), [])

    def test_target_exit_and_daily_report_use_same_records(self):
        self.admit(target="60")
        res = self.desk.mark("60.00")
        self.assertEqual(res.exit_reason, EXIT_TARGET_PREMIUM)
        day = self.desk.clock().date().isoformat()
        report = self.desk.route.daily_report(day)
        self.assertTrue(report["projection_consistent"], report["projection_issues"])
        self.assertTrue(report["journal_consistent"])
        self.assertEqual(report["execution_route"], "OMS_PAPER")
        self.assertEqual(report["oms_filled_orders"], 2)
        self.assertEqual(report["oms_open_positions"], {})
        self.assertEqual(report["realised_net_pnl"], res.net_pnl)
        self.assertEqual(report["reconciliation_outcome"], "CLEAN")

    def test_unfilled_exit_keeps_position_open_and_retries(self):
        self.admit()
        self.desk.route.venue.script_submit(REJECT)
        self.assertIsNone(self.desk.mark("44.00"))
        self.assertIsNotNone(self.desk.ledger.open)
        events = [e["event"] for e in self.desk.ledger.repo.list_events()]
        self.assertIn(EXIT_PENDING, events)
        self.assertEqual(sum(p.net_qty for p in self.desk.route.store.positions()), 10 * self.desk.ledger.open.lots)
        res = self.desk.mark("43.50")
        self.assertIsNotNone(res)
        self.assertEqual(res.exit_premium, Decimal("43.50"))
        self.assertEqual(self.desk.route.projection_issues(), [])

    def test_exit_allowed_while_emergency_stop_engaged(self):
        self.admit()
        self.desk.estop.activate_stop(actor="owner", reason="synthetic", correlation_id="rw-estop")
        res = self.desk.mark("44.00")
        self.assertIsNotNone(res)
        self.assertEqual([p for p in self.desk.route.store.positions() if p.net_qty], [])

    def test_mark_without_trigger_submits_nothing(self):
        self.admit()
        before = len(self.desk.route.store.list_orders())
        self.assertIsNone(self.desk.mark("48.00"))
        self.assertEqual(len(self.desk.route.store.list_orders()), before)


class RecoveryTests(_Base):
    def test_restart_keeps_one_consistent_lifecycle(self):
        t = self.admit()
        self.desk = self.desk.rebuild()
        self.assertEqual(self.desk.route.recon.status().outcome, "CLEAN")
        self.assertEqual(self.desk.route.projection_issues(), [])
        self.assertEqual(self.desk.route.venue.net_positions()[("NFO", CONTRACT.symbol)], 10 * self.desk.ledger.open.lots)
        res = self.desk.mark("44.00")
        self.assertIsNotNone(res)
        self.assertEqual(self.desk.ledger.repo.get_trade(t.paper_trade_id)["status"], "CLOSED")
        self.assertEqual(self.desk.route.projection_issues(), [])

    def test_lost_ledger_write_after_fill_is_completed_by_replay(self):
        original = self.desk.ledger.admit
        calls = {"n": 0}

        def failing_admit(*a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise sqlite3.OperationalError("synthetic disk failure")
            return original(*a, **kw)

        self.desk.ledger.admit = failing_admit
        with self.assertRaises(sqlite3.OperationalError):
            self.desk.run()
        self.assertTrue(self.desk.route.projection_issues())
        self.assertEqual(self.desk.route.projection_issues(
            pending_entry=self.desk.route.store.list_orders()[0].client_order_id), [])
        t = self.desk.run()
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertIn("replay", t.reason_detail)
        self.assertEqual(len(self.desk.route.store.list_orders()), 1)
        self.assertEqual(self.desk.route.projection_issues(), [])

    def test_route_refuses_entries_before_startup_and_with_foreign_ledger(self):
        route = self.desk.route
        route._started = False
        self.assertEqual(self.desk.run().status, pl.STATUS_BLOCKED)
        route._started = True
        other = OptionsPaperService()
        t = pl.run_workflow(
            bars=_bars(BULL), chain=[eng.ChainRow(CONTRACT, _quote(CONTRACT, "50.00", "50.10"))], spot=SPOT,
            now=self.desk.clock(), ledger=other, stop=_stop(CONTRACT.symbol, set_at=self.desk.clock()), target=None,
            max_stop_age_seconds=TEST_MAX_STOP_AGE, settings=TEST_SETTINGS, bounds=TEST_BOUNDS,
            cost_per_lot=TEST_COSTS, risk_profile_id="rw", risk_profile_approved_at=NOW.isoformat(),
            execution_route=route,
        )
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertIsNone(other.open)


class PaperVenueTests(unittest.TestCase):
    def test_venue_persists_book_and_refuses_non_limit_orders(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            clock = Clock()
            path = Path(tmp) / "venue.sqlite"
            venue = PaperVenueBroker(path, clock=clock)
            pay = BrokerOrderPayload(tag="QXABC", exchange="NFO", tradingsymbol=CONTRACT.symbol,
                                     transaction_type="BUY", quantity=20, order_type="LIMIT", product="NRML",
                                     validity="DAY", price=Decimal("50.05"))
            ack = venue.submit(pay)
            with self.assertRaises(BrokerRejectedError):
                venue.submit(BrokerOrderPayload(tag="QXDEF", exchange="NFO", tradingsymbol=CONTRACT.symbol,
                                                transaction_type="BUY", quantity=10, order_type="MARKET",
                                                product="NRML", validity="DAY", market_protection=Decimal("2")))
            again = PaperVenueBroker(path, clock=clock)
            self.assertEqual(again.net_positions(), {("NFO", CONTRACT.symbol): 20})
            hist = again.fetch_order_history(ack.broker_order_id)
            self.assertEqual(hist[-1].status, "COMPLETE")
            self.assertEqual(again.fetch_order_trades(ack.broker_order_id)[0].price, Decimal("50.05"))
            second = again.submit(BrokerOrderPayload(tag="QXGHI", exchange="NFO", tradingsymbol=CONTRACT.symbol,
                                                     transaction_type="SELL", quantity=20, order_type="LIMIT",
                                                     product="NRML", validity="DAY", price=Decimal("51")))
            self.assertNotEqual(second.broker_order_id, ack.broker_order_id)
            trade_ids = {t.trade_id for oid in again.order_ids() for t in again.fetch_order_trades(oid)}
            self.assertEqual(len(trade_ids), 2)


class LegacyAndSafetyTests(unittest.TestCase):
    def test_direct_paper_path_unchanged_without_executor(self):
        from tests.test_options_pipeline import _run

        led = OptionsPaperService()
        t = _run(led)
        self.assertEqual(t.status, pl.STATUS_ADMITTED)
        self.assertNotIn("execution", led.repo.get_trade(t.paper_trade_id))
        res = led.mark(Decimal("44"), NOW + timedelta(minutes=1))
        self.assertEqual(res.exit_premium, Decimal("44"))

    def test_safety_flags_unchanged(self):
        self.assertFalse(exec_gates.REAL_EXECUTION_AVAILABLE)
        self.assertFalse(exec_gates.order_mutation_enabled())
        from src.broker_auth import gates as auth_gates

        self.assertFalse(auth_gates.LIVE_BROKER_AUTH_ENABLED)


if __name__ == "__main__":
    unittest.main()
