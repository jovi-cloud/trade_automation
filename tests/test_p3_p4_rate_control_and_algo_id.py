"""Focused tests for QORVEX P3 (Rate Control) and P4 (Algo Identification)."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.compliance import (
    ALGO_MODE_GENERIC,
    ALGO_MODE_REGISTERED,
    ALGO_MODE_UNVERIFIED,
    AlgoIdentificationError,
    AuditTrailStore,
    CentralOrderRateController,
    OrderIdentification,
    RateLimitConfig,
    RateLimitError,
    StrategyGovernanceRegistry,
    default_audit_db_path,
)
from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.authorisation import INTENT_ENTRY, SIDE_BUY, build_order_authorisation
from src.execution.broker_models import BrokerReadSnapshot
from src.execution.gateway import ExecutionGateway, ExecutionGatewayError
from src.execution.integration import OUTCOME_BLOCKED, PipelineExecutionRoute, admit_via_execution_gateway
from src.execution.ledger import BrokerOrderLedger
from src.execution.mock_kite import MockKiteAdapter
from src.execution.reconciliation import OrderReconciliationEngine
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, OptionsPaperService
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")


def _sample_sizing() -> sz.SizingDecision:
    return sz.SizingDecision(
        approved=True,
        reason_code="OK",
        reason_detail="OK",
        candidate_id="cand-p34",
        symbol="NIFTY26DEC25800CE",
        lots=1,
        quantity=75,
        per_lot_worst_loss=Decimal("750"),
        worst_case_total_loss=Decimal("750"),
        exposure=Decimal("7500"),
    )


def _sample_risk_snapshot() -> dict:
    return {
        "risk_settings": {
            "per_trade_risk": "100",
            "daily_loss_ceiling": "400",
            "max_trades_per_day": 3,
            "max_open_positions": 1,
            "max_exposure": "10000",
            "max_spread_pct": "2",
            "min_volume": 100,
            "max_quote_age_seconds": 10,
            "max_metadata_age_days": 7,
        },
        "risk_bounds": {
            "per_trade_risk": ["100", "5000"],
            "daily_loss_ceiling": ["100", "10000"],
            "max_trades_per_day": [1, 10],
            "max_open_positions": [1, 3],
            "max_exposure": ["10000", "500000"],
            "max_spread_pct": ["0.5", "5"],
            "min_volume": [1, 1000],
            "max_quote_age_seconds": [1, 30],
            "max_metadata_age_days": [1, 30],
        },
        "cost_per_lot": {"transaction_costs": "10", "slippage": "5"},
        "lots": 1,
        "quantity": 75,
    }


class P3RateControlTests(unittest.TestCase):
    def test_limits_calendar_second_boundaries_exchanges_and_lower_broker_limit(self) -> None:
        cfg = RateLimitConfig(exchange_limits_ops={"NFO": 10, "NSE": 10}, broker_limit_ops=3)
        ctrl = CentralOrderRateController(cfg)
        t0 = datetime(2026, 12, 21, 10, 0, 0, microsecond=100000, tzinfo=IST)

        # 1..3 allowed within same calendar second (broker_limit=3 < exchange_limit=10)
        d1 = ctrl.check_and_consume(exchange="NFO", correlation_id="c1", now=t0)
        d2 = ctrl.check_and_consume(exchange="NFO", correlation_id="c2", now=t0 + timedelta(milliseconds=200))
        d3 = ctrl.check_and_consume(exchange="NSE", correlation_id="c3", now=t0 + timedelta(milliseconds=400))
        self.assertTrue(d1.allowed and d2.allowed and d3.allowed)
        self.assertEqual(d3.remaining_capacity, 0)

        # 4th in same calendar second exceeds broker_limit=3
        d4 = ctrl.check_and_consume(exchange="NFO", correlation_id="c4", now=t0 + timedelta(milliseconds=600))
        self.assertFalse(d4.allowed)
        self.assertIn("broker_rolling_1s_limit_exceeded", d4.reason)

        # Next calendar second (after 1.0s rolling window clears) resets cleanly
        t1 = t0 + timedelta(seconds=1, milliseconds=500)
        d5 = ctrl.check_and_consume(exchange="NFO", correlation_id="c5", now=t1)
        self.assertTrue(d5.allowed)
        self.assertEqual(d5.request_count, 1)

    def test_independent_exchange_limit_concurrent_threads_and_fail_closed(self) -> None:
        # Invalid configuration rejected
        with self.assertRaises(RateLimitError):
            RateLimitConfig(broker_limit_ops=0)
        with self.assertRaises(RateLimitError):
            RateLimitConfig(exchange_limits_ops={"NFO": -1})

        cfg = RateLimitConfig(exchange_limits_ops={"NFO": 2, "NSE": 2}, broker_limit_ops=5)
        ctrl = CentralOrderRateController(cfg)
        t0 = datetime(2026, 12, 21, 10, 0, 5, tzinfo=IST)

        # Unknown exchange and naive/backwards clock fail closed
        self.assertFalse(ctrl.check_and_consume(exchange="MCX", correlation_id="u1", now=t0).allowed)
        self.assertFalse(
            ctrl.check_and_consume(exchange="NFO", correlation_id="u2", now=datetime(2026, 12, 21, 10, 0)).allowed
        )

        # Concurrent requests cannot exceed exchange_limit=2
        barrier = threading.Barrier(6)
        results: list[bool] = []
        lock = threading.Lock()

        def worker(i: int) -> None:
            barrier.wait()
            res = ctrl.check_and_consume(exchange="NFO", correlation_id=f"conc-{i}", now=t0)
            with lock:
                results.append(res.allowed)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(1 for x in results if x), 2)

        # Independent NSE counter still has capacity in the same second
        self.assertTrue(ctrl.check_and_consume(exchange="NSE", correlation_id="nse-1", now=t0).allowed)

        # Clock backwards jump fails closed
        self.assertFalse(
            ctrl.check_and_consume(exchange="NSE", correlation_id="back", now=t0 - timedelta(seconds=5)).allowed
        )

    def test_restart_counter_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "rate.sqlite"
            t0 = datetime(2026, 12, 21, 10, 1, 0, tzinfo=IST)
            cfg = RateLimitConfig(exchange_limits_ops={"NFO": 10}, broker_limit_ops=2)
            c1 = CentralOrderRateController(cfg, db_path=db)
            self.assertTrue(c1.check_and_consume(exchange="NFO", correlation_id="r1", now=t0).allowed)
            self.assertTrue(c1.check_and_consume(exchange="NFO", correlation_id="r2", now=t0).allowed)

            # Simulated process restart in same calendar second must preserve counter=2 and reject 3rd
            c2 = CentralOrderRateController(cfg, db_path=db)
            d3 = c2.check_and_consume(exchange="NFO", correlation_id="r3", now=t0)
            self.assertFalse(d3.allowed)
            self.assertIn("broker_rolling_1s_limit_exceeded", d3.reason)


class P4AlgoIdentificationAndGatewayTests(unittest.TestCase):
    def test_typed_algo_id_vs_tag_validation(self) -> None:
        # Registered & generic modes map distinct algo_id and tag
        reg_id = OrderIdentification(
            registration_mode=ALGO_MODE_REGISTERED,
            exchange_algo_id="NSE_ALGO_9001",
            broker_order_tag="qrx01",
            strategy_version_id="ver-1",
            decision_id="dec-1",
            correlation_id="corr-1",
            identifier_source="NSE_EXCHANGE_ISSUED",
        )
        self.assertEqual(reg_id.to_broker_payload_fields(), {"algo_id": "NSE_ALGO_9001", "tag": "qrx01"})

        gen_id = OrderIdentification(
            registration_mode=ALGO_MODE_GENERIC,
            generic_algo_id="GENERIC_RETAIL_01",
            broker_order_tag="qrx02",
            strategy_version_id="ver-1",
            decision_id="dec-1",
            correlation_id="corr-2",
            identifier_source="BROKER_CONFIRMED",
        )
        self.assertEqual(gen_id.to_broker_payload_fields(), {"algo_id": "GENERIC_RETAIL_01", "tag": "qrx02"})

        # Unverified mode refuses broker payload emission (never fabricates)
        unverified = OrderIdentification(
            registration_mode=ALGO_MODE_UNVERIFIED,
            broker_order_tag="qrx03",
            strategy_version_id="ver-1",
            decision_id="dec-1",
            correlation_id="corr-3",
        )
        with self.assertRaises(AlgoIdentificationError):
            unverified.to_broker_payload_fields()

        # Tag cannot substitute for algo_id; invalid tag rejected
        with self.assertRaises(AlgoIdentificationError):
            OrderIdentification(
                registration_mode=ALGO_MODE_REGISTERED,
                exchange_algo_id="qrx01",
                broker_order_tag="qrx01",
                strategy_version_id="ver-1",
                decision_id="dec-1",
                correlation_id="corr-4",
            )
        with self.assertRaises(AlgoIdentificationError):
            OrderIdentification(
                registration_mode=ALGO_MODE_REGISTERED,
                exchange_algo_id="NSE_ALGO_9001",
                broker_order_tag="TOO_LONG_TAG!",
                strategy_version_id="ver-1",
                decision_id="dec-1",
                correlation_id="corr-5",
            )

    def test_gateway_pipeline_audit_reconciliation_and_rate_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger_path = root / "data" / "ledger.sqlite"
            ledger = BrokerOrderLedger(ledger_path)
            gov = StrategyGovernanceRegistry(root / "data" / "gov.sqlite")
            try:
                v = gov.register_version(
                    strategy_id="nifty_index_decision_v1",
                    strategy_version="3.0.0",
                    strategy_config={"a": 1},
                    code_release_id="17e3802",
                    actor="OWNER",
                )
                gov.start_validation(v.version_id, actor="SYSTEM")
                gov.record_validation_result(v.version_id, passed=True, evidence_refs=["ok.json"], actor="SYSTEM")
                gov.approve_version(v.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
                gov.deploy_version(v.version_id, actor="OWNER")

                store = AuditTrailStore(default_audit_db_path(ledger_path))
                ctrl = CentralOrderRateController(
                    RateLimitConfig(exchange_limits_ops={"NFO": 10}, broker_limit_ops=1),
                    db_path=root / "data" / "rate.sqlite",
                    audit_store=store,
                )
                adapter = MockKiteAdapter()
                gw = ExecutionGateway(
                    ledger,
                    adapter,
                    audit_store=store,
                    governance_registry=gov,
                    strategy_version_id=v.version_id,
                    require_governance=True,
                    rate_controller=ctrl,
                    require_rate_control=True,
                    require_algo_identification=True,
                )

                now = datetime(2026, 12, 21, 10, 5, 0, tzinfo=IST)
                ident = OrderIdentification(
                    registration_mode=ALGO_MODE_GENERIC,
                    generic_algo_id="GENERIC_RETAIL_01",
                    broker_order_tag="qrx300",
                    strategy_version_id=v.version_id,
                    decision_id="dec-300",
                    correlation_id="corr-300",
                    identifier_source="TEST_VERIFIED",
                )
                auth1 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-1",
                    created_at=now,
                    order_identification=ident,
                )
                out1 = gw.submit(auth1, now=now)
                self.assertFalse(out1.idempotent_replay)
                # Replay in same second returns idempotent_replay without touching adapter
                self.assertTrue(gw.submit(auth1, now=now).idempotent_replay)
                self.assertEqual(len(adapter.submit_calls), 1)

                # 2nd distinct order in same second hits broker_limit=1 BEFORE adapter
                auth2 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-2",
                    created_at=now,
                    order_identification=ident,
                )
                with self.assertRaises(ExecutionGatewayError) as ctx:
                    gw.submit(auth2, now=now)
                self.assertIn("rate_limit_refused", str(ctx.exception))
                self.assertEqual(len(adapter.submit_calls), 1)

                # Reconciliation preserves order_identification in audit
                recon = OrderReconciliationEngine(ledger, audit_store=store)
                recon.reconcile_snapshot(BrokerReadSnapshot(complete=True, orders=(), trades=(), positions=()))

                events = store.list_events()
                self.assertTrue(any(e.event_type == "COMPLIANCE_DECISION" and not e.payload["allowed"] for e in events))
                self.assertTrue(any(e.event_type == "RECONCILIATION_RESULT" and e.payload["order_identifications"] for e in events))
                self.assertTrue(store.verify_integrity().valid)

                # PipelineExecutionRoute blocks unverified algo_id when require_algo_identification=True
                paper_svc = OptionsPaperService(root / "data" / "paper.sqlite")
                route = PipelineExecutionRoute(
                    gateway=gw,
                    governance_registry=gov,
                    strategy_version_id=v.version_id,
                    require_governance=True,
                    order_identification=OrderIdentification(
                        registration_mode=ALGO_MODE_UNVERIFIED,
                        strategy_version_id=v.version_id,
                        decision_id="dec-unv",
                        correlation_id="corr-unv",
                    ),
                )
                res_blk = admit_via_execution_gateway(
                    route,
                    trace_id="tr-pipe-1",
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    selected_symbol="NIFTY26DEC25800CE",
                    option_type="CE",
                    stop=ManualStop(stop_premium=Decimal("90"), source="OWNER", set_at=now, contract_symbol="NIFTY26DEC25800CE"),
                    target=None,
                    cost_per_lot=TradeCosts(transaction_costs=Decimal("10"), slippage=Decimal("5")),
                    max_stop_age_seconds=300,
                    now=now + timedelta(seconds=2),
                    paper_ledger=paper_svc,
                )
                self.assertEqual(res_blk.outcome, OUTCOME_BLOCKED)
                self.assertEqual(res_blk.reason_code, "EXECUTION_GATEWAY_BLOCKED")
            finally:
                ledger.close()

            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())

    def test_place_modify_cancel_shared_opm_daily_multiprocess_and_omit_algo_id(self) -> None:
        import subprocess
        import sys
        from src.compliance import (
            ALGO_MODE_REGISTRATION_FREE_OMIT,
            REQUEST_TYPE_CANCEL,
            REQUEST_TYPE_MODIFY,
            REQUEST_TYPE_PLACE,
        )

        # 1. ALGO_MODE_REGISTRATION_FREE_OMIT omits algo_id cleanly without fabricating
        omit_ident = OrderIdentification(
            registration_mode=ALGO_MODE_REGISTRATION_FREE_OMIT,
            broker_order_tag="qrx09",
            strategy_version_id="ver-1",
            decision_id="dec-1",
            correlation_id="corr-omit",
            identifier_source="ZERODHA_FAQ_UNDER_10_OPS",
        )
        self.assertEqual(omit_ident.to_broker_payload_fields(), {"tag": "qrx09"})
        self.assertNotIn("algo_id", omit_ident.to_broker_payload_fields())

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger_path = root / "data" / "ledger.sqlite"
            rate_db = root / "data" / "rate.sqlite"
            ledger = BrokerOrderLedger(ledger_path)
            try:
                cfg = RateLimitConfig(
                    exchange_limits_ops={"NFO": 10},
                    broker_limit_ops=2,
                    broker_limit_opm=3,
                    broker_limit_daily=2,
                )
                ctrl = CentralOrderRateController(cfg, db_path=rate_db)
                adapter = MockKiteAdapter()
                gw1 = ExecutionGateway(ledger, adapter, rate_controller=ctrl, require_rate_control=True)
                gw2 = ExecutionGateway(ledger, adapter, rate_controller=ctrl, require_rate_control=True)

                t0 = datetime(2026, 12, 21, 10, 10, 0, tzinfo=IST)
                # 1st PLACE via gw1 (consumes OPS=1, OPM=1, DAY=1)
                a1 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-m1",
                    created_at=t0,
                )
                gw1.submit(a1, now=t0)

                # MODIFY via gw2 in same second shares OPS=2, OPM=2, does NOT increment DAY
                m1 = gw2.admit_modify_order(client_order_id="mod-1", exchange="NFO", now=t0)
                self.assertEqual(m1["minute_count"], 2)
                self.assertEqual(m1["daily_count"], 0)

                # 3rd request in next second (same minute): CANCEL via gw1 -> OPM=3, allowed
                t1 = t0 + timedelta(seconds=1)
                c1 = gw1.admit_cancel_order(client_order_id="can-1", exchange="NFO", now=t1)
                self.assertEqual(c1["minute_count"], 3)

                # 4th request in same minute (next second): PLACE hits broker_limit_opm=3
                t2 = t0 + timedelta(seconds=2)
                a2 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-m2",
                    created_at=t2,
                )
                with self.assertRaises(ExecutionGatewayError) as ctx_min:
                    gw2.submit(a2, now=t2)
                self.assertIn("broker_minute_limit_exceeded", str(ctx_min.exception))

                # Next minute: 2nd PLACE succeeds (DAY=2), 3rd PLACE hits broker_limit_daily=2
                t_min2 = t0 + timedelta(minutes=1)
                a3 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-m3",
                    created_at=t_min2,
                )
                gw1.submit(a3, now=t_min2)
                a4 = build_order_authorisation(
                    decision=_sample_sizing(),
                    risk_snapshot=_sample_risk_snapshot(),
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-m4",
                    created_at=t_min2 + timedelta(seconds=1),
                )
                with self.assertRaises(ExecutionGatewayError) as ctx_day:
                    gw2.submit(a4, now=t_min2 + timedelta(seconds=1))
                self.assertIn("broker_daily_limit_exceeded", str(ctx_day.exception))
            finally:
                ledger.close()

            # Multi-process counter sharing across separate OS processes
            mp_db = root / "data" / "mp_rate.sqlite"
            worker_code = (
                "from datetime import datetime; from pathlib import Path; from zoneinfo import ZoneInfo; "
                "from src.compliance import CentralOrderRateController, RateLimitConfig; "
                "ctrl = CentralOrderRateController(RateLimitConfig(broker_limit_ops=2), db_path=Path(r'"
                + str(mp_db)
                + "')); "
                "t = datetime(2026, 12, 21, 11, 0, 0, tzinfo=ZoneInfo('Asia/Kolkata')); "
                "print(ctrl.check_and_consume(exchange='NFO', correlation_id='p', now=t).allowed)"
            )
            p1 = subprocess.run([sys.executable, "-c", worker_code], capture_output=True, text=True, check=True)
            p2 = subprocess.run([sys.executable, "-c", worker_code], capture_output=True, text=True, check=True)
            p3 = subprocess.run([sys.executable, "-c", worker_code], capture_output=True, text=True, check=True)
            self.assertEqual([p1.stdout.strip(), p2.stdout.strip(), p3.stdout.strip()], ["True", "True", "False"])


if __name__ == "__main__":
    unittest.main()
