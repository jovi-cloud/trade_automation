"""R1.6 focused tests: REAL read-only desk host with genuine feed/liveness bindings.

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

from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FEED_UNKNOWN, FeedStatus
from src.desk_ops.health import HEALTHY, UNKNOWN
from src.desk_ops.owner_inputs import save_desk_config_json
from src.execution.broker_models import (
    BROKER_ORDER_COMPLETE,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
)
from src.execution.collector_liveness import (
    PROC_ALIVE,
    PROC_IDENTITY_MISMATCH,
    PROC_STOPPED,
    PROC_UNKNOWN,
    CollectorLivenessProbe,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.real_readonly_desk_host import (
    RealDeskHostError,
    RealReadOnlyDeskHost,
    RealReadOnlyDeskHostPaths,
)
from src.execution.real_readonly_desk_host_main import main as desk_host_main
from src.execution.real_readonly_feed_bindings import (
    bind_underlying_from_completed_bars,
    compose_feed_bundle,
)
from src.execution.reconciliation_schedule import paper_schedule_policy
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.monitoring.paper_collector_supervision import (
    REASON_NO_LOCK,
    REASON_OWNER_IDENTITY_MISMATCH,
    REASON_OWNER_NOT_LIVE,
    REASON_OWNER_UNINSPECTABLE,
    REASON_SUPERVISED,
    SupervisionVerdict,
)

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 3, 2, 10, 30, tzinfo=IST)
SYMBOL = "NIFTY26MAR24000CE"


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


def _bar(opened: datetime) -> MarketBar:
    return MarketBar(
        symbol="NIFTY 50",
        exchange="NSE",
        timeframe="5m",
        timestamp=opened,
        open=Decimal("22000"),
        high=Decimal("22010"),
        low=Decimal("21990"),
        close=Decimal("22005"),
        volume=1000,
        source="synthetic",
        is_complete=True,
        volume_status=VOLUME_AVAILABLE,
    )


class _MutableFeed:
    def __init__(self, state=FEED_CONNECTED, *, allowed=True):
        self.state = state
        self.allowed = allowed

    def status(self, now):
        return FeedStatus("test", self.state, now, "")

    def assess(self, now):
        return SimpleNamespace(allowed=self.allowed)


class _VerdictProbe:
    """Scriptable ownership verifier for CollectorLivenessProbe tests."""

    def __init__(self, verdict: SupervisionVerdict):
        self.verdict = verdict
        self.calls = 0

    def __call__(self, lock_path, inspector=None):
        self.calls += 1
        return self.verdict


def _empty_snap():
    return BrokerReadSnapshot(
        orders=(), trades=(), positions=(), complete=True, detail="ok"
    )


def _write_fresh_collector_status(path: Path) -> None:
    """Append a status line; evidence becomes FRESH after CollectorStatusSource sees growth."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Pre-seed so first observe marks UNDATED, then append for FRESH.
    path.write_text("", encoding="utf-8")
    line = (
        '{"event":"status","status":{"persistence_enabled":true,"persistence_healthy":true,'
        '"unpersisted_candles":0,"capacity_exhausted":false,"overflow_events":0,'
        '"backpressure_active":false,"dropped_ticks":0,"backpressure_dropped_ticks":0}}\n'
    )
    # First write establishes baseline size; second append dates evidence.
    path.write_text(line, encoding="utf-8")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)


def _fresh_collector(source, now: datetime, log_path: Path | None = None) -> None:
    """Drive CollectorStatusSource past UNDATED into FRESH evidence at ``now``.

    Observation timestamps are kept at or before ``now`` so a later start(now=now)
    still sees non-negative FRESH age.
    """
    path = Path(source._path) if log_path is None else log_path  # noqa: SLF001
    t0 = now - timedelta(seconds=5)
    t1 = now - timedelta(seconds=3)
    t2 = now - timedelta(seconds=1)
    # First observe: establish baseline (UNDATED).
    source.observe(t0, max_age_seconds=120)
    line = (
        '{"event":"status","status":{"persistence_enabled":true,"persistence_healthy":true,'
        '"unpersisted_candles":0,"capacity_exhausted":false,"overflow_events":0,'
        '"backpressure_active":false,"dropped_ticks":0,"backpressure_dropped_ticks":0}}\n'
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    view = source.observe(t1, max_age_seconds=120)
    if view.state != HEALTHY:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
        view = source.observe(t2, max_age_seconds=120)
    if view.state != HEALTHY:
        raise AssertionError(
            f"collector not HEALTHY after fresh writes: state={view.state} "
            f"evidence={view.evidence} process={view.process}"
        )


class RealReadOnlyDeskHostTests(unittest.TestCase):
    def setUp(self):
        RealReadOnlyDeskHost.reset_active_for_tests()
        from src.execution.real_operator import RealReadOnlyOperator

        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.desk = self.root / "desk_config.json"
        save_desk_config_json(self.desk, _owner_profile())
        self.collector_log = self.root / "collector.jsonl"
        _write_fresh_collector_status(self.collector_log)
        self.lock_path = self.root / "supervisor.lock"
        self.underlying = bind_underlying_from_completed_bars(
            [_bar(NOW - timedelta(minutes=5))],
            max_age_seconds=120,
        )
        self.options = _MutableFeed(FEED_CONNECTED, allowed=True)
        self.broker = MockBrokerReadClient(snapshot=_empty_snap())
        self.verifier = _VerdictProbe(
            SupervisionVerdict(True, REASON_SUPERVISED, owner_pid=4242)
        )
        self.liveness = CollectorLivenessProbe(
            self.lock_path, ownership_verifier=self.verifier
        )
        self.host = RealReadOnlyDeskHost(
            paths=RealReadOnlyDeskHostPaths(
                ledger=self.root / "ledger.sqlite",
                desk_config=self.desk,
                collector_status_log=self.collector_log,
                collector_lock_path=self.lock_path,
            ),
            broker_read=self.broker,
        )
        self.host.compose_bindings_from_sources(
            underlying_feed=self.underlying,
            options_feed=self.options,
            liveness_probe=self.liveness,
            max_collector_evidence_age_seconds=120,
        )
        _fresh_collector(self.host.feed_bundle.collector_source, NOW)

    def tearDown(self):
        try:
            self.host.stop()
        except Exception:  # noqa: BLE001
            pass
        RealReadOnlyDeskHost.reset_active_for_tests()
        from src.execution.real_operator import RealReadOnlyOperator

        RealReadOnlyOperator.reset_active_for_tests()
        self._tmp.cleanup()

    def _start(self, **kwargs):
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        return self.host.start(now=kwargs.get("now", NOW), after_restart=kwargs.get("after_restart", False))

    def test_01_genuine_feed_injection_and_start_stop(self):
        status = self.host.status()
        self.assertEqual(status["collector_process_state"], PROC_ALIVE)
        started = self._start()
        self.assertEqual(started["host_state"], "RUNNING")
        self.assertTrue(started["ready"])
        self.assertEqual(started["underlying_feed_state"], FEED_CONNECTED)
        self.assertTrue(started.get("feeds", {}).get("options_feed_allowed"))
        self.assertEqual(started["collector_health_state"], HEALTHY)
        self.assertIsNone(started["endurance_claim"])

        stopped = self.host.stop()
        self.assertEqual(stopped["host_state"], "STOPPED")
        self.assertTrue(stopped["collector_untouched"])
        with self.assertRaises(RealDeskHostError):
            self.host.supervise_once(now=NOW)

    def test_02_feed_disconnect_and_recovery(self):
        self._start()
        self.options.state = FEED_DISCONNECTED
        self.options.allowed = False
        status = self.host.supervise_once(now=NOW + timedelta(seconds=1))
        self.assertTrue(any("options" in str(r) for r in status["blocked_reasons"]))

        self.options.state = FEED_CONNECTED
        self.options.allowed = True
        # Re-run periodic after interval so reconciliation stays ok.
        status2 = self.host.supervise_once(now=NOW + timedelta(seconds=35))
        self.assertFalse(any(str(r).startswith("options:") for r in status2["blocked_reasons"]))

    def test_03_stale_underlying_blocks_start(self):
        stale_underlying = bind_underlying_from_completed_bars(
            [_bar(NOW - timedelta(minutes=60))],
            max_age_seconds=120,
        )
        self.host.compose_bindings_from_sources(
            underlying_feed=stale_underlying,
            options_feed=self.options,
            liveness_probe=self.liveness,
            max_collector_evidence_age_seconds=120,
        )
        _fresh_collector(self.host.feed_bundle.collector_source, NOW)
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError) as ctx:
            self.host.start(now=NOW)
        self.assertIn("underlying_feed_unhealthy", str(ctx.exception))

    def test_04_collector_process_alive_stopped_unknown(self):
        alive = CollectorLivenessProbe(
            self.lock_path,
            ownership_verifier=_VerdictProbe(
                SupervisionVerdict(True, REASON_SUPERVISED, owner_pid=1)
            ),
        ).report()
        self.assertEqual(alive.process_state, PROC_ALIVE)
        self.assertTrue(alive.process_alive)

        stopped = CollectorLivenessProbe(
            self.lock_path,
            ownership_verifier=_VerdictProbe(
                SupervisionVerdict(False, REASON_OWNER_NOT_LIVE, owner_pid=1)
            ),
        ).report()
        self.assertEqual(stopped.process_state, PROC_STOPPED)
        self.assertFalse(stopped.process_alive)

        unknown = CollectorLivenessProbe(
            self.lock_path,
            ownership_verifier=_VerdictProbe(
                SupervisionVerdict(False, REASON_OWNER_UNINSPECTABLE, owner_pid=1)
            ),
        ).report()
        self.assertEqual(unknown.process_state, PROC_UNKNOWN)
        self.assertFalse(unknown.process_alive)

        no_lock = CollectorLivenessProbe(
            self.lock_path,
            ownership_verifier=_VerdictProbe(SupervisionVerdict(False, REASON_NO_LOCK)),
        ).report()
        self.assertEqual(no_lock.process_state, PROC_STOPPED)

    def test_05_stale_pid_identity_mismatch_blocks(self):
        self.verifier.verdict = SupervisionVerdict(
            False, REASON_OWNER_IDENTITY_MISMATCH, owner_pid=99
        )
        report = self.liveness.report()
        self.assertEqual(report.process_state, PROC_IDENTITY_MISMATCH)
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError) as ctx:
            self.host.start(now=NOW)
        self.assertIn("IDENTITY_MISMATCH", str(ctx.exception))

    def test_06_supervisor_restart_visible(self):
        self._start()
        # Mid-session identity loss (supervisor restart / PID reuse).
        self.verifier.verdict = SupervisionVerdict(
            False, REASON_OWNER_IDENTITY_MISMATCH, owner_pid=7
        )
        status = self.host.supervise_once(now=NOW + timedelta(seconds=2))
        self.assertTrue(
            any("IDENTITY_MISMATCH" in str(r) for r in status["blocked_reasons"])
        )
        # Recovery after supervisor back.
        self.verifier.verdict = SupervisionVerdict(
            True, REASON_SUPERVISED, owner_pid=8
        )
        status2 = self.host.supervise_once(now=NOW + timedelta(seconds=36))
        self.assertEqual(status2["collector_process_state"], PROC_ALIVE)

    def test_07_missing_risk_confirmation(self):
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError) as ctx:
            self.host.start(now=NOW)
        self.assertIn("risk_session_confirmation_required", str(ctx.exception))

    def test_08_broker_read_failure(self):
        self.broker.set_error(TimeoutError("broker_down"))
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError):
            self.host.start(now=NOW)

    def test_09_reconciliation_mismatch(self):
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
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError):
            self.host.start(now=NOW)

    def test_10_restart_and_graceful_shutdown(self):
        self._start()
        ledger = self.host.paths.ledger
        self.host.stop()
        self.assertFalse(self.host.status()["session_real_enabled"])

        restart_now = NOW + timedelta(hours=1)
        host2 = RealReadOnlyDeskHost(
            paths=RealReadOnlyDeskHostPaths(
                ledger=ledger,
                desk_config=self.desk,
                collector_status_log=self.collector_log,
                collector_lock_path=self.lock_path,
            ),
            broker_read=MockBrokerReadClient(snapshot=_empty_snap()),
        )
        host2.compose_bindings_from_sources(
            underlying_feed=bind_underlying_from_completed_bars(
                [_bar(restart_now - timedelta(minutes=5))],
                max_age_seconds=120,
            ),
            options_feed=_MutableFeed(allowed=True),
            liveness_probe=CollectorLivenessProbe(
                self.lock_path,
                ownership_verifier=_VerdictProbe(
                    SupervisionVerdict(True, REASON_SUPERVISED, owner_pid=1)
                ),
            ),
            max_collector_evidence_age_seconds=120,
        )
        _fresh_collector(host2.feed_bundle.collector_source, restart_now)
        host2.confirm_risk_profile()
        host2.enable_session(explicit=True)
        started = host2.start(now=restart_now, after_restart=True)
        self.assertTrue(started["ready"])
        host2.stop()

    def test_11_duplicate_host_prevention(self):
        self._start()
        other = RealReadOnlyDeskHost(
            paths=RealReadOnlyDeskHostPaths(
                ledger=self.root / "other.sqlite",
                desk_config=self.desk,
                collector_status_log=self.collector_log,
                collector_lock_path=self.lock_path,
            ),
            broker_read=MockBrokerReadClient(snapshot=_empty_snap()),
        )
        other.compose_bindings_from_sources(
            underlying_feed=self.underlying,
            options_feed=_MutableFeed(allowed=True),
            liveness_probe=self.liveness,
            max_collector_evidence_age_seconds=120,
        )
        other.confirm_risk_profile()
        other.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError) as ctx:
            other.start(now=NOW)
        self.assertIn("duplicate_real_desk_host_refused", str(ctx.exception))
        other.stop()

    def test_12_paper_regression_and_no_mutation(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertFalse(paper_schedule_policy().enabled)
        from src.desk_ops import live_paper_provider as lpp

        self.assertNotIn("RealReadOnlyDeskHost", inspect.getsource(lpp))
        for name in ("place_order", "modify_order", "cancel_order"):
            self.assertFalse(
                hasattr(self.host, name) and callable(getattr(self.host, name, None))
            )
        self.assertNotIn("place_order(", inspect.getsource(RealReadOnlyDeskHost))

    def test_13_secret_redaction(self):
        started = self._start()
        blob = str(started).lower()
        for forbidden in ("access_token", "api_secret", "api_key", "password", "request_token"):
            self.assertNotIn(forbidden, blob)

    def test_14_jsonl_alone_not_healthy_without_liveness(self):
        dead = CollectorLivenessProbe(
            self.lock_path,
            ownership_verifier=_VerdictProbe(SupervisionVerdict(False, REASON_NO_LOCK)),
        )
        bundle = compose_feed_bundle(
            underlying_feed=self.underlying,
            options_feed=self.options,
            collector_status_log=self.collector_log,
            liveness_probe=dead,
            max_collector_evidence_age_seconds=120,
        )
        with self.collector_log.open("a", encoding="utf-8") as handle:
            handle.write(
                '{"event":"status","status":{"persistence_enabled":true,'
                '"persistence_healthy":true,"unpersisted_candles":0,'
                '"capacity_exhausted":false,"overflow_events":0,'
                '"backpressure_active":false,"dropped_ticks":0,'
                '"backpressure_dropped_ticks":0}}\n'
            )
        view = bundle.collector_source.observe(NOW, max_age_seconds=120)
        self.assertNotEqual(view.state, HEALTHY)
        self.assertIn(view.state, {UNKNOWN, "CRITICAL"})

    def test_15_cli_status_no_autostart(self):
        code = desk_host_main(
            [
                "status",
                "--ledger",
                str(self.root / "cli.sqlite"),
                "--desk-config",
                str(self.desk),
            ]
        )
        self.assertEqual(code, 0)

    def test_16_stale_options_blocks(self):
        self.options.allowed = False
        self.options.state = FEED_UNKNOWN
        self.host.confirm_risk_profile()
        self.host.enable_session(explicit=True)
        with self.assertRaises(RealDeskHostError) as ctx:
            self.host.start(now=NOW)
        self.assertIn("options_feed_unhealthy", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
