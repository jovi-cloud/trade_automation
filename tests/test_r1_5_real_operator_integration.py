"""R1.5 focused tests: REAL read-only operator + genuine prerequisite wiring.

No live Kite, no order mutation, no PostgreSQL, no secrets exposure.
"""

from __future__ import annotations

import inspect
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FeedStatus
from src.desk_ops.health import HEALTHY, UNKNOWN, Alert, CollectorView
from src.desk_ops.owner_inputs import save_desk_config_json
from src.execution.broker_models import (
    BROKER_ORDER_COMPLETE,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.ledger import STATE_FILLED, STATE_UNCERTAIN
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.real_operator import (
    RealOperatorError,
    RealOperatorHealthBindings,
    RealOperatorPaths,
    RealReadOnlyOperator,
)
from src.execution.real_operator_main import main as real_operator_main
from src.execution.reconciliation_schedule import paper_schedule_policy

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)
SYMBOL = "NIFTY26MAR24000CE"
CONTRACT = f"NFO:{SYMBOL}"


def _owner_profile(**overrides):
    base = {
        "environment": "PAPER_LIVE_DATA",
        "stop_freshness_seconds": 300,
        "max_underlying_age_seconds": 120,
        "max_quote_age_seconds": 10,
        "max_collector_evidence_age_seconds": 120,
        "risk_settings": {
            "per_trade_risk": "1000",
            "daily_loss_ceiling": "3000",
            "max_trades_per_day": 3,
            "max_open_positions": 1,
            "max_exposure": "100000",
            "max_spread_pct": "2",
            "min_volume": 100,
            "max_quote_age_seconds": 10,
            "max_metadata_age_days": 7,
        },
        "risk_bounds": {
            "per_trade_risk": ["100", "5000"],
            "daily_loss_ceiling": ["500", "10000"],
            "max_trades_per_day": [1, 10],
            "max_open_positions": [1, 3],
            "max_exposure": ["10000", "500000"],
            "max_spread_pct": ["0.5", "5"],
            "min_volume": [1, 1000],
            "max_quote_age_seconds": [1, 30],
            "max_metadata_age_days": [1, 30],
        },
        "cost_per_lot": {"transaction_costs": "10", "slippage": "5"},
    }
    base.update(overrides)
    return base


class _HealthyCollector:
    def observe(self, now, *, max_age_seconds):
        return CollectorView(
            state=HEALTHY,
            process="ALIVE",
            evidence="FRESH",
            evidence_age_seconds=1.0,
            exit_code=None,
            exit_reasons=(),
            persistence_healthy=True,
            unpersisted_candles=0,
            backpressure_active=False,
            dropped_ticks=0,
            shutdown_clean=None,
            alerts=(),
        )


class _StaleCollector:
    def observe(self, now, *, max_age_seconds):
        return CollectorView(
            state=UNKNOWN,
            process="ALIVE",
            evidence="STALE",
            evidence_age_seconds=9999.0,
            exit_code=None,
            exit_reasons=(),
            persistence_healthy=True,
            unpersisted_candles=0,
            backpressure_active=False,
            dropped_ticks=0,
            shutdown_clean=None,
            alerts=(Alert("WARNING", "STALE", "stale"),),
        )


class _Feed:
    def __init__(self, state: str = FEED_CONNECTED, *, allowed: bool | None = None):
        self._state = state
        self._allowed = allowed

    def status(self, now):
        return FeedStatus("test", self._state, now, "")

    def assess(self, now):
        if self._allowed is None:
            return SimpleNamespace(allowed=self._state == FEED_CONNECTED)
        return SimpleNamespace(allowed=self._allowed)


def _empty_snap():
    return BrokerReadSnapshot(
        orders=(), trades=(), positions=(), complete=True, detail="ok"
    )


def _auth(trace_id="trace-r15-1"):
    from src.desk_ops.risk_profile import build_admission_risk_snapshot
    from src.execution.authorisation import INTENT_ENTRY, SIDE_BUY, build_order_authorisation
    from src.operational_risk import option_sizing as sz
    from src.operational_risk.option_sizing import ContractMetadata, OptionQuote
    from src.risk.config import TradeCosts

    settings = sz.RiskSettings(
        per_trade_risk=Decimal("1000"),
        daily_loss_ceiling=Decimal("3000"),
        max_trades_per_day=3,
        max_open_positions=1,
        max_exposure=Decimal("100000"),
        max_spread_pct=Decimal("2"),
        min_volume=100,
        max_quote_age_seconds=10,
        max_metadata_age_days=7,
    )
    bounds = sz.RiskSettingBounds(
        per_trade_risk=(Decimal("100"), Decimal("5000")),
        daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
        max_trades_per_day=(1, 10),
        max_open_positions=(1, 3),
        max_exposure=(Decimal("10000"), Decimal("500000")),
        max_spread_pct=(Decimal("0.5"), Decimal("5")),
        min_volume=(1, 1000),
        max_quote_age_seconds=(1, 30),
        max_metadata_age_days=(1, 30),
    )
    costs = TradeCosts(Decimal("10"), Decimal("5"))
    contract = ContractMetadata(
        symbol=SYMBOL,
        underlying="NIFTY",
        expiry=NOW.date() + timedelta(days=10),
        strike=Decimal("24000"),
        option_type="CE",
        lot_size=25,
        multiplier=Decimal("1"),
        tick_size=Decimal("0.05"),
        as_of=NOW,
    )
    quote = OptionQuote(
        symbol=SYMBOL, bid=Decimal("100"), ask=Decimal("102"), volume=500, quote_time=NOW
    )
    decision = sz.size_option_trade(
        candidate_id="c1",
        contract=contract,
        quote=quote,
        entry_premium=Decimal("101"),
        stop_premium=Decimal("80"),
        settings=settings,
        bounds=bounds,
        cost_per_lot=costs,
        now=NOW,
        trades_today=0,
        open_positions=0,
        daily_realized_loss=Decimal("0"),
        open_exposure=Decimal("0"),
    )
    snap = build_admission_risk_snapshot(
        settings=settings,
        bounds=bounds,
        cost_per_lot=costs,
        decision=decision,
        risk_profile_id="risk-r15",
        risk_profile_approved_at=NOW.isoformat(),
    )
    return build_order_authorisation(
        decision=decision,
        risk_snapshot=snap,
        contract_id=CONTRACT,
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id=trace_id,
        created_at=NOW,
        ttl=timedelta(seconds=120),
    )


class RealOperatorIntegrationTests(unittest.TestCase):
    def setUp(self):
        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.desk = self.root / "desk_config.json"
        saved = save_desk_config_json(self.desk, _owner_profile())
        self.risk_profile_id = saved["risk_profile_id"]
        self.broker = MockBrokerReadClient(snapshot=_empty_snap())
        self.operator = RealReadOnlyOperator(
            paths=RealOperatorPaths(
                ledger=self.root / "ledger.sqlite",
                desk_config=self.desk,
                collector_status_log=self.root / "collector.jsonl",
            ),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(FEED_CONNECTED),
                options_feed=_Feed(FEED_CONNECTED, allowed=True),
                max_collector_evidence_age_seconds=120,
            ),
            broker_read=self.broker,
        )

    def tearDown(self):
        try:
            self.operator.stop()
        except Exception:  # noqa: BLE001
            pass
        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp.cleanup()

    def _start(self, **kwargs):
        self.operator.confirm_risk_profile()
        self.operator.enable_session(explicit=True)
        return self.operator.start(now=kwargs.get("now", NOW), after_restart=kwargs.get("after_restart", False))

    def test_01_start_stop_status(self):
        status = self.operator.status()
        self.assertFalse(status["session_real_enabled"])
        self.assertIn("session_real_not_enabled", status["blocked_reasons"])

        started = self._start()
        self.assertTrue(started["ready"])
        self.assertTrue(started["started"])
        self.assertEqual(started["reconciliation_status"], "matched")
        self.assertFalse(started["order_mutation_enabled"])

        stopped = self.operator.stop()
        self.assertEqual(stopped["app_state"], "STOPPED")
        self.assertFalse(stopped["session_real_enabled"])
        self.assertTrue(stopped["collector_untouched"])
        # Stopped runtime refuses new work.
        with self.assertRaises(RealOperatorError):
            self.operator.tick(now=NOW)

    def test_02_duplicate_runtime_prevention(self):
        self._start()
        other = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=self.root / "other.sqlite", desk_config=self.desk),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(),
                options_feed=_Feed(allowed=True),
            ),
            broker_read=MockBrokerReadClient(snapshot=_empty_snap()),
        )
        other.confirm_risk_profile()
        other.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            other.start(now=NOW)
        self.assertIn("duplicate_real_runtime_refused", str(ctx.exception))
        other.stop()

        with self.assertRaises(RealOperatorError) as ctx2:
            self.operator.start(now=NOW)
        self.assertIn("duplicate_start_refused", str(ctx2.exception))

    def test_03_missing_risk_profile_blocks(self):
        op = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=self.root / "l2.sqlite", desk_config=None),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(),
                options_feed=_Feed(allowed=True),
            ),
            broker_read=self.broker,
        )
        op.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            op.start(now=NOW)
        self.assertIn("desk_config_path_missing", str(ctx.exception))
        op.stop()

    def test_04_unconfirmed_risk_blocks(self):
        self.operator.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            self.operator.start(now=NOW)
        self.assertIn("risk_session_confirmation_required", str(ctx.exception))

    def test_05_stale_collector_blocks(self):
        self.operator.health.collector_source = _StaleCollector()
        self.operator.confirm_risk_profile()
        self.operator.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            self.operator.start(now=NOW)
        self.assertIn("collector_unhealthy", str(ctx.exception))

    def test_06_unhealthy_feed_blocks(self):
        self.operator.health.options_feed = _Feed(FEED_DISCONNECTED, allowed=False)
        self.operator.confirm_risk_profile()
        self.operator.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            self.operator.start(now=NOW)
        self.assertIn("options_feed_unhealthy", str(ctx.exception))

    def test_07_missing_kite_auth_blocks_production_path(self):
        op = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=self.root / "l3.sqlite", desk_config=self.desk),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(),
                options_feed=_Feed(allowed=True),
            ),
            broker_read=None,
            provider=None,
            allow_production_kite_read=False,
        )
        op.confirm_risk_profile()
        op.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            op.start(now=NOW)
        self.assertIn("broker_read_not_configured", str(ctx.exception))
        op.stop()

    def test_08_failed_initial_reconciliation(self):
        # Unknown broker order → initial reconciliation fails closed.
        self.broker.set_snapshot(
            BrokerReadSnapshot(
                orders=(
                    BrokerOrderView(
                        broker_order_id="FOREIGN",
                        client_order_id=None,
                        exchange="NFO",
                        tradingsymbol=SYMBOL,
                        status=BROKER_ORDER_COMPLETE,
                        quantity=25,
                        filled_quantity=25,
                        pending_quantity=0,
                        average_price=Decimal("101"),
                    ),
                ),
                trades=(),
                positions=(
                    BrokerPositionView(
                        exchange="NFO",
                        tradingsymbol=SYMBOL,
                        quantity=25,
                        average_price=Decimal("101"),
                    ),
                ),
                complete=True,
                detail="mismatch",
            )
        )
        self.operator.confirm_risk_profile()
        self.operator.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            self.operator.start(now=NOW)
        self.assertIn("startup_failed", str(ctx.exception))
        self.assertFalse(self.operator.status()["started"])

    def test_09_broker_api_error_fail_closed(self):
        self.broker.set_error(TimeoutError("down"))
        self.operator.confirm_risk_profile()
        self.operator.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError):
            self.operator.start(now=NOW)

    def test_10_periodic_and_recovery(self):
        self._start(now=NOW)
        # Too early for periodic.
        tick = self.operator.tick(now=NOW + timedelta(seconds=5))
        self.assertFalse(tick["periodic_ran"])
        tick2 = self.operator.tick(now=NOW + timedelta(seconds=35))
        self.assertTrue(tick2["periodic_ran"])
        self.assertTrue(tick2["periodic_ok"])

        # Recovery path callable while running.
        recovered = self.operator.recover_uncertain(now=NOW + timedelta(seconds=40))
        self.assertTrue(recovered["recovery_ok"])
        pre = self.operator.reconcile_before_admission(now=NOW + timedelta(seconds=41))
        self.assertTrue(pre["pre_admission_ok"])
        allowed, _ = self.operator.admissions_allowed()
        self.assertTrue(allowed)

    def test_11_session_enablement_resets_on_restart(self):
        self._start()
        self.operator.stop()
        # New operator instance = process restart semantics.
        op2 = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=self.root / "ledger.sqlite", desk_config=self.desk),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(),
                options_feed=_Feed(allowed=True),
            ),
            broker_read=MockBrokerReadClient(snapshot=_empty_snap()),
        )
        self.assertFalse(op2.status()["session_real_enabled"])
        with self.assertRaises(RealOperatorError):
            op2.start(now=NOW, after_restart=True)
        op2.confirm_risk_profile()
        op2.enable_session(explicit=True)
        started = op2.start(now=NOW + timedelta(hours=1), after_restart=True)
        self.assertTrue(started["ready"])
        self.assertEqual(started["runtime"]["last_trigger"], "AFTER_APPLICATION_RESTART")
        op2.stop()

    def test_12_uncertain_recovery_across_restart(self):
        auth = _auth(trace_id="trace-r15-restart")
        # Start empty first to create ledger file via runtime, then stop and seed.
        self._start()
        ledger_path = self.operator.paths.ledger
        runtime_ledger = self.operator._runtime.ledger  # noqa: SLF001 — test seed
        runtime_ledger.record_authorised(auth)
        runtime_ledger.mark_submitted(auth.client_order_id)
        runtime_ledger.apply_broker_update(
            auth.client_order_id,
            new_state=STATE_UNCERTAIN,
            broker_order_id="B-R15",
        )
        self.operator.stop()

        qty = auth.quantity
        snap = BrokerReadSnapshot(
            orders=(
                BrokerOrderView(
                    broker_order_id="B-R15",
                    client_order_id=auth.client_order_id,
                    exchange="NFO",
                    tradingsymbol=SYMBOL,
                    status=BROKER_ORDER_COMPLETE,
                    quantity=qty,
                    filled_quantity=qty,
                    pending_quantity=0,
                    average_price=Decimal("101"),
                ),
            ),
            trades=(
                BrokerTradeView(
                    trade_id="T1",
                    broker_order_id="B-R15",
                    exchange="NFO",
                    tradingsymbol=SYMBOL,
                    quantity=qty,
                    average_price=Decimal("101"),
                    client_order_id=auth.client_order_id,
                ),
            ),
            positions=(
                BrokerPositionView(
                    exchange="NFO",
                    tradingsymbol=SYMBOL,
                    quantity=qty,
                    average_price=Decimal("101"),
                ),
            ),
            complete=True,
            detail="ok",
        )
        op2 = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=ledger_path, desk_config=self.desk),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=_Feed(),
                options_feed=_Feed(allowed=True),
            ),
            broker_read=MockBrokerReadClient(snapshot=snap),
        )
        op2.confirm_risk_profile()
        op2.enable_session(explicit=True)
        started = op2.start(now=NOW + timedelta(hours=2), after_restart=True)
        self.assertTrue(started["ready"])
        self.assertEqual(op2._runtime.ledger.get(auth.client_order_id).state, STATE_FILLED)  # noqa: SLF001
        op2.stop()

    def test_13_secret_redaction_in_status(self):
        started = self._start()
        blob = str(started).lower()
        for forbidden in ("access_token", "api_secret", "api_key", "password", "request_token"):
            self.assertNotIn(forbidden, blob)

    def test_14_paper_unchanged_and_no_mutation(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertFalse(paper_schedule_policy().enabled)
        from src.desk_ops import live_paper_provider as lpp

        self.assertNotIn("RealReadOnlyOperator", inspect.getsource(lpp))
        for name in ("place_order", "modify_order", "cancel_order"):
            self.assertFalse(hasattr(self.operator, name) and callable(getattr(self.operator, name, None)))
        source = inspect.getsource(RealReadOnlyOperator)
        self.assertNotIn("place_order(", source)

    def test_15_cli_status_no_autostart(self):
        code = real_operator_main(
            [
                "status",
                "--ledger",
                str(self.root / "cli_ledger.sqlite"),
                "--desk-config",
                str(self.desk),
            ]
        )
        self.assertEqual(code, 0)

    def test_16_cli_run_requires_confirm_flag(self):
        code = real_operator_main(
            [
                "run",
                "--ledger",
                str(self.root / "cli_ledger2.sqlite"),
                "--desk-config",
                str(self.desk),
            ]
        )
        self.assertEqual(code, 2)

    def test_17_explicit_enable_required(self):
        self.operator.confirm_risk_profile()
        with self.assertRaises(RealOperatorError):
            self.operator.enable_session(explicit=False)
        with self.assertRaises(RealOperatorError):
            self.operator.start(now=NOW)

    def test_18_missing_feed_sources_fail_closed(self):
        op = RealReadOnlyOperator(
            paths=RealOperatorPaths(ledger=self.root / "l4.sqlite", desk_config=self.desk),
            health=RealOperatorHealthBindings(
                collector_source=_HealthyCollector(),
                underlying_feed=None,
                options_feed=None,
            ),
            broker_read=MockBrokerReadClient(snapshot=_empty_snap()),
        )
        op.confirm_risk_profile()
        op.enable_session(explicit=True)
        with self.assertRaises(RealOperatorError) as ctx:
            op.start(now=NOW)
        msg = str(ctx.exception)
        self.assertIn("underlying_feed_source_missing", msg)
        self.assertIn("options_feed_source_missing", msg)
        op.stop()


if __name__ == "__main__":
    unittest.main()
