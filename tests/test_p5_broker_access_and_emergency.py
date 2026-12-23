"""P5: Broker Access, Network Security & Emergency Controls Readiness tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from src.compliance.audit_trail import AuditBackupError
from src.compliance import (
    AuditBackupScheduler,
    AuditTrailStore,
    CentralOrderRateController,
    EmergencyStopController,
    EmergencyStopError,
    OffHostEncryptionPolicy,
    RateLimitConfig,
    StaticIpConfig,
    StaticIpError,
    StaticIpVerificationService,
    UnconfiguredOffHostBackupTarget,
    default_audit_db_path,
)
from src.compliance.rate_control import (
    REQUEST_TYPE_CANCEL,
    REQUEST_TYPE_MODIFY,
    REQUEST_TYPE_PLACE,
)
from src.execution.authorisation import (
    INTENT_ENTRY,
    SIDE_BUY,
    OrderAuthorisation,
    build_order_authorisation,
)
from src.execution.broker_models import (
    BROKER_ORDER_OPEN,
    BrokerOrderView,
    BrokerReadSnapshot,
)
from src.execution.gateway import ExecutionGateway, ExecutionGatewayError
from src.execution.ledger import BrokerOrderLedger, STATE_UNCERTAIN
from src.execution.mock_kite import MockBrokerEvent, MockKiteAdapter
from src.execution.reconciliation import OrderReconciliationEngine
from src.integrations.kite.auth import (
    KiteAuthConfig,
    KiteAuthService,
    KiteSessionExpiredError,
)
from src.operational_risk import option_sizing as sz


def _make_auth(
    trace_id: str = "tr-p5-1",
    *,
    now: datetime | None = None,
) -> OrderAuthorisation:
    sizing = sz.SizingDecision(
        approved=True,
        reason_code="OK",
        reason_detail="OK",
        candidate_id="cand-p5",
        symbol="NIFTY26DEC25800CE",
        lots=1,
        quantity=75,
        per_lot_worst_loss=Decimal("750"),
        worst_case_total_loss=Decimal("750"),
        exposure=Decimal("7500"),
    )
    risk_snapshot = {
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
    return build_order_authorisation(
        decision=sizing,
        risk_snapshot=risk_snapshot,
        contract_id="NFO:NIFTY26DEC25800CE",
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id=trace_id,
        created_at=now or datetime.now(timezone.utc),
    )


class P5BrokerRateControlTests(unittest.TestCase):
    def test_01_rolling_1s_broker_limit_across_calendar_second_boundary(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "rc.sqlite"
            audit = AuditTrailStore(Path(tmp) / "audit.sqlite")
            ctrl = CentralOrderRateController(
                config=RateLimitConfig(
                    exchange_limits_ops={"NSE": 10, "NFO": 10},
                    broker_limit_ops=3,
                    broker_limit_opm=400,
                    broker_limit_daily=5000,
                    rolling_window_seconds=1.0,
                ),
                db_path=db,
                audit_store=audit,
            )
            t0 = datetime(2026, 12, 20, 4, 0, 0, 800_000, tzinfo=timezone.utc)
            for i in range(3):
                d = ctrl.check_and_consume(
                    exchange="NFO",
                    correlation_id=f"c-{i}",
                    now=t0 + timedelta(milliseconds=10 * i),
                    request_type=REQUEST_TYPE_PLACE,
                )
                self.assertTrue(d.allowed)
                self.assertEqual(d.rolling_1s_count, i + 1)

            # Next calendar second (t=1.100s) is a NEW exchange calendar second,
            # but still within rolling 1.0s window from t=0.800s -> blocked by broker rolling 1s limit!
            t_next_cal = datetime(2026, 12, 20, 4, 0, 1, 100_000, tzinfo=timezone.utc)
            blocked = ctrl.check_and_consume(
                exchange="NFO",
                correlation_id="c-blocked",
                now=t_next_cal,
                request_type=REQUEST_TYPE_MODIFY,
            )
            self.assertFalse(blocked.allowed)
            self.assertIn("broker_rolling_1s_limit_exceeded", blocked.reason)

            # After t=1.850s (> 1.0s after all 3), rolling window clears and admits again.
            t_after = datetime(2026, 12, 20, 4, 0, 1, 850_000, tzinfo=timezone.utc)
            allowed = ctrl.check_and_consume(
                exchange="NFO",
                correlation_id="c-after",
                now=t_after,
                request_type=REQUEST_TYPE_CANCEL,
            )
            self.assertTrue(allowed.allowed)
            self.assertEqual(allowed.rolling_1s_count, 1)

    def test_02_rolling_limit_persists_across_instances_and_concurrent_threads(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "rc_shared.sqlite"
            cfg = RateLimitConfig(
                exchange_limits_ops={"NSE": 10, "NFO": 10},
                broker_limit_ops=4,
                broker_limit_opm=400,
                broker_limit_daily=5000,
                rolling_window_seconds=1.0,
            )
            c1 = CentralOrderRateController(config=cfg, db_path=db)
            c2 = CentralOrderRateController(config=cfg, db_path=db)
            t0 = datetime(2026, 12, 20, 4, 1, 0, 500_000, tzinfo=timezone.utc)
            results: list[bool] = []
            lock = threading.Lock()

            def _worker(ctrl: CentralOrderRateController, idx: int) -> None:
                dec = ctrl.check_and_consume(
                    exchange="NSE",
                    correlation_id=f"thr-{idx}",
                    now=t0 + timedelta(milliseconds=idx),
                )
                with lock:
                    results.append(dec.allowed)

            threads = [
                threading.Thread(target=_worker, args=(c1 if i % 2 == 0 else c2, i))
                for i in range(6)
            ]
            for th in threads:
                th.start()
            for th in threads:
                th.join()

            self.assertEqual(sum(1 for r in results if r), 4)
            self.assertEqual(sum(1 for r in results if not r), 2)


class P5KiteSessionLifecycleTests(unittest.TestCase):
    def test_03_session_status_expired_and_logout_without_exposing_secrets(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            token_path = Path(tmp) / "kite_token.json"
            token_path.write_text(
                '{"access_token": "SECRET_TOKEN_XYZ", "user_id": "AB1234", "exchanges": ["NSE"]}',
                encoding="utf-8",
            )
            cfg = KiteAuthConfig(
                api_key="dummy_key",
                api_secret="dummy_secret",
                token_store_path=token_path,
            )
            svc = KiteAuthService(cfg)

            def _expired() -> dict:
                raise KiteSessionExpiredError("token expired")

            svc.verify_stored_session = _expired  # type: ignore[method-assign]
            status = svc.session_status()
            self.assertFalse(status["valid"])
            self.assertEqual(status["status"], "EXPIRED_OR_MISSING")
            self.assertIn("2FA", status["recovery_instruction"])
            self.assertNotIn("SECRET_TOKEN_XYZ", str(status))

            logout_res = svc.logout_local_session()
            self.assertTrue(logout_res)
            self.assertFalse(token_path.exists())


class P5StaticIpReadinessTests(unittest.TestCase):
    def test_04_static_ip_fail_closed_and_match_ready(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            audit = AuditTrailStore(Path(tmp) / "audit.sqlite")

            with self.assertRaises(StaticIpError):
                StaticIpConfig(primary_ip="not-an-ip")

            unconf = StaticIpVerificationService(StaticIpConfig(), audit_store=audit)
            r0 = unconf.verify(correlation_id="ip-unconf")
            self.assertFalse(r0.ready)
            self.assertEqual(r0.status, "UNCONFIGURED")

            def _boom() -> str:
                raise RuntimeError("network unreachable")

            fail_lookup = StaticIpVerificationService(
                StaticIpConfig(primary_ip="203.0.113.10"),
                ip_lookup_fn=_boom,
                audit_store=audit,
            )
            r1 = fail_lookup.verify(correlation_id="ip-err")
            self.assertFalse(r1.ready)
            self.assertEqual(r1.status, "LOOKUP_FAILED")

            mismatch = StaticIpVerificationService(
                StaticIpConfig(primary_ip="203.0.113.10", secondary_ip="203.0.113.11"),
                ip_lookup_fn=lambda: "198.51.100.99",
                audit_store=audit,
            )
            r2 = mismatch.verify(correlation_id="ip-mismatch")
            self.assertFalse(r2.ready)
            self.assertEqual(r2.status, "MISMATCH")

            ok = StaticIpVerificationService(
                StaticIpConfig(primary_ip="203.0.113.10", secondary_ip="203.0.113.11"),
                ip_lookup_fn=lambda: "203.0.113.11",
                audit_store=audit,
            )
            r3 = ok.verify(correlation_id="ip-ok")
            self.assertTrue(r3.ready)
            self.assertEqual(r3.matched_slot, "SECONDARY")
            self.assertGreaterEqual(len(audit.list_events(event_type="COMPLIANCE_DECISION")), 4)


class P5EmergencyStopAndRecoveryTests(unittest.TestCase):
    def test_05_emergency_stop_persists_blocks_gateway_and_requires_human_recovery(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(default_audit_db_path(tmp_dir / "ledger.sqlite"))
            estop_db = tmp_dir / "emergency_stop.sqlite"
            ctrl1 = EmergencyStopController(estop_db, audit_store=audit)
            ctrl1.activate_stop(
                actor="OPERATOR_1",
                reason="manual_halt_test",
                correlation_id="estop-1",
            )

            ctrl2 = EmergencyStopController(estop_db, audit_store=audit)
            self.assertTrue(ctrl2.read_state().stopped)

            ledger = BrokerOrderLedger(tmp_dir / "ledger.sqlite")
            adapter = MockKiteAdapter(script=[])
            gw = ExecutionGateway(ledger, adapter, audit_store=audit, emergency_stop=ctrl2)
            with self.assertRaises(ExecutionGatewayError) as ctx:
                gw.submit(_make_auth("tr-estop"))
            self.assertIn("emergency_stop_refused", str(ctx.exception))

            with self.assertRaises(EmergencyStopError):
                ctrl2.authorize_recovery(
                    actor="AI_AGENT",
                    actor_type="SYSTEM",
                    reason="auto_resume",
                    correlation_id="estop-ai",
                )
            self.assertTrue(ctrl2.read_state().stopped)

            ctrl2.authorize_recovery(
                actor="OWNER_1",
                actor_type="HUMAN_OWNER",
                reason="verified_safe",
                correlation_id="estop-clear",
            )
            self.assertFalse(ctrl2.read_state().stopped)
            ctrl2.assert_admissions_allowed()

    def test_06_emergency_stop_fails_closed_on_missing_or_corrupt_state(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            estop_db = Path(tmp) / "emergency_stop.sqlite"
            ctrl = EmergencyStopController(estop_db)
            with sqlite3.connect(estop_db) as conn:
                conn.execute("DELETE FROM emergency_stop_state")
                conn.commit()
            with self.assertRaises(EmergencyStopError):
                ctrl.assert_admissions_allowed()

            estop_db.write_bytes(b"not-a-sqlite-db")
            with self.assertRaises(EmergencyStopError):
                ctrl.assert_admissions_allowed()


class P5UncertainStateAndBackupTests(unittest.TestCase):
    def test_07_timeout_marks_uncertain_blocks_conflicting_and_reconciles(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            ledger = BrokerOrderLedger(tmp_dir / "ledger.sqlite")
            adapter = MockKiteAdapter(
                script=[MockBrokerEvent(state=STATE_UNCERTAIN, detail="network_timeout")]
            )
            gw = ExecutionGateway(ledger, adapter)
            auth1 = _make_auth("tr-timeout-1")
            out1 = gw.submit(auth1)
            self.assertEqual(out1.record.state, STATE_UNCERTAIN)

            # Conflicting new submission on same contract/side is blocked while UNCERTAIN exists
            with self.assertRaises(ExecutionGatewayError) as ctx:
                gw.submit(_make_auth("tr-timeout-2"))
            self.assertIn("uncertain", str(ctx.exception).lower())

            # Reconciliation resolves UNCERTAIN -> ACKED when broker snapshot shows OPEN order
            snap = BrokerReadSnapshot(
                complete=True,
                orders=(
                    BrokerOrderView(
                        broker_order_id="BRK-999",
                        client_order_id=auth1.client_order_id,
                        tradingsymbol="NIFTY26DEC25800CE",
                        exchange="NFO",
                        transaction_type="BUY",
                        quantity=75,
                        filled_quantity=0,
                        pending_quantity=75,
                        status=BROKER_ORDER_OPEN,
                        average_price=None,
                    ),
                ),
                trades=(),
                positions=(),
                detail="ok",
            )
            recon = OrderReconciliationEngine(ledger=ledger)
            report = recon.reconcile_snapshot(snap)
            self.assertTrue(report.matched)
            self.assertGreaterEqual(len(report.recoveries), 1)

    def test_08_offhost_encryption_policy_fail_closed_and_scheduler_visibility(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="p5_test",
                actor="SYSTEM",
                correlation_id="bak-1",
                payload={"ok": True},
            )
            target = UnconfiguredOffHostBackupTarget(
                encryption_policy=OffHostEncryptionPolicy(require_encryption=True, key_id=None)
            )
            failures: list[str] = []
            sched = AuditBackupScheduler(
                audit,
                tmp_dir / "backups",
                on_failure=failures.append,
                off_host_target=target,
            )
            with self.assertRaises(AuditBackupError) as ctx:
                sched.run_once()
            self.assertIn("off_host_encryption_key_missing", str(ctx.exception))
            self.assertIsNotNone(sched.last_error)
            self.assertEqual(len(failures), 1)


if __name__ == "__main__":
    unittest.main()
