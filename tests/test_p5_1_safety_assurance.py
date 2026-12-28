"""QORVEX P5.1: Safety Assurance Audit & Targeted Corrections tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import multiprocessing
import os
from pathlib import Path
import tempfile
import threading
import unittest

from src.compliance import (
    Aes256GcmBackupEncryptor,
    AuditBackupError,
    AuditBackupManager,
    AuditTrailStore,
    CentralOrderRateController,
    EmergencyStopController,
    EmergencyStopError,
    OffHostEncryptionPolicy,
    RateLimitConfig,
    StaticIpConfig,
    StaticIpVerificationService,
)
from src.execution import REAL_EXECUTION_AVAILABLE, broker_execution_status, order_mutation_enabled
from src.execution.authorisation import (
    INTENT_ENTRY,
    SIDE_BUY,
    OrderAuthorisation,
    build_order_authorisation,
)
from src.execution.gateway import ExecutionGateway, ExecutionGatewayError
from src.execution.ledger import BrokerOrderLedger
from src.execution.mock_kite import MockKiteAdapter
from src.integrations.kite.order_read import KiteBrokerReadClient
from src.operational_risk import option_sizing as sz

_SPAWN_JOIN_TIMEOUT_S = 120.0

def _mp_rolling_worker(
    db_path_str: str,
    ts_iso: str,
    worker_id: int,
    barrier_ready_q,
    start_evt,
    out_q,
) -> None:
    cfg = RateLimitConfig(
        exchange_limits_ops={"NSE": 10, "NFO": 10},
        broker_limit_ops=3,
        broker_limit_opm=400,
        broker_limit_daily=5000,
        rolling_window_seconds=1.0,
    )
    ctrl = CentralOrderRateController(config=cfg, db_path=Path(db_path_str))
    ts = datetime.fromisoformat(ts_iso)
    barrier_ready_q.put(worker_id)
    start_evt.wait(timeout=10.0)
    admitted = 0
    for i in range(2):
        dec = ctrl.check_and_consume(
            exchange="NFO",
            correlation_id=f"mp-{worker_id}-{i}",
            now=ts + timedelta(milliseconds=10 * worker_id + i),
        )
        if dec.allowed:
            admitted += 1
    out_q.put(admitted)


def _mp_estop_reader_worker(estop_db_str: str, out_q) -> None:
    ctrl = EmergencyStopController(Path(estop_db_str))
    try:
        ctrl.assert_admissions_allowed()
        out_q.put("ALLOWED")
    except EmergencyStopError as exc:
        out_q.put(f"BLOCKED:{exc}")


def _make_auth(trace_id: str, *, now: datetime | None = None) -> OrderAuthorisation:
    sizing = sz.SizingDecision(
        approved=True,
        reason_code="OK",
        reason_detail="OK",
        candidate_id="cand-p51",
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


class P51CrossProcessRateControlTests(unittest.TestCase):
    def test_01_multiprocess_rolling_1s_broker_limit_enforced_atomically(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "rc_mp.sqlite"
            ctx = multiprocessing.get_context("spawn")
            ready_q = ctx.Queue()
            out_q = ctx.Queue()
            start_evt = ctx.Event()
            # Choose timestamp near calendar-second boundary (0.950s) so 4 processes
            # span two calendar seconds while still inside the same rolling 1.0s window.
            ts = datetime(2026, 12, 20, 4, 30, 0, 950_000, tzinfo=timezone.utc)
            procs = [
                ctx.Process(
                    target=_mp_rolling_worker,
                    args=(str(db), ts.isoformat(), wid, ready_q, start_evt, out_q),
                )
                for wid in range(4)
            ]
            for p in procs:
                p.start()
            for _ in range(4):
                ready_q.get(timeout=_SPAWN_JOIN_TIMEOUT_S)
            start_evt.set()
            for p in procs:
                p.join(timeout=_SPAWN_JOIN_TIMEOUT_S)
                self.assertEqual(p.exitcode, 0)

            total_admitted = sum(out_q.get(timeout=5.0) for _ in range(4))
            self.assertEqual(total_admitted, 3)

    def test_02_multiple_gateways_share_persistent_rate_and_estop_state(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            rc_db = tmp_dir / "shared_rc.sqlite"
            es_db = tmp_dir / "shared_estop.sqlite"
            cfg = RateLimitConfig(
                exchange_limits_ops={"NSE": 10, "NFO": 10},
                broker_limit_ops=2,
            )
            rc1 = CentralOrderRateController(config=cfg, db_path=rc_db)
            rc2 = CentralOrderRateController(config=cfg, db_path=rc_db)
            es1 = EmergencyStopController(es_db)
            es2 = EmergencyStopController(es_db)

            gw1 = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "ledger1.sqlite"),
                MockKiteAdapter(),
                rate_controller=rc1,
                emergency_stop=es1,
            )
            gw2 = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "ledger2.sqlite"),
                MockKiteAdapter(),
                rate_controller=rc2,
                emergency_stop=es2,
            )
            now = datetime(2026, 12, 20, 4, 31, 0, 100_000, tzinfo=timezone.utc)
            gw1.submit(_make_auth("tr-g1", now=now), now=now)
            gw2.submit(_make_auth("tr-g2", now=now), now=now + timedelta(milliseconds=10))
            with self.assertRaises(ExecutionGatewayError) as ctx:
                gw1.submit(_make_auth("tr-g3", now=now), now=now + timedelta(milliseconds=20))
            self.assertIn("broker_rolling_1s_limit_exceeded", str(ctx.exception))


class P51EmergencyStopAuditTests(unittest.TestCase):
    def test_03_emergency_stop_shared_across_processes_and_concurrent_activation(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            es_db = tmp_dir / "estop_mp.sqlite"
            ctrl = EmergencyStopController(es_db)
            ctrl.activate_stop(actor="OPERATOR", reason="mp_halt", correlation_id="mp-1")

            ctx = multiprocessing.get_context("spawn")
            out_q = ctx.Queue()
            p = ctx.Process(target=_mp_estop_reader_worker, args=(str(es_db), out_q))
            p.start()
            # A spawn child re-imports this module (~2.5 s idle, incl. kiteconnect); under full-suite
            # CPU contention that was measured at ~40 s, so the bound covers start-up, not the check.
            p.join(timeout=_SPAWN_JOIN_TIMEOUT_S)
            self.assertEqual(p.exitcode, 0)
            res = out_q.get(timeout=5.0)
            self.assertTrue(res.startswith("BLOCKED:"))

            # Concurrent activation + submission test
            ctrl.authorize_recovery(
                actor="OWNER",
                actor_type="HUMAN_OWNER",
                reason="reset_for_race_test",
                correlation_id="mp-2",
            )
            gw = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "ledger.sqlite"),
                MockKiteAdapter(),
                emergency_stop=ctrl,
            )
            ctrl.activate_stop(actor="OPERATOR", reason="race_halt", correlation_id="mp-3")
            errors: list[str] = []
            lock = threading.Lock()

            def _submitter(idx: int) -> None:
                try:
                    gw.submit(_make_auth(f"tr-race-{idx}"))
                except ExecutionGatewayError as exc:
                    with lock:
                        errors.append(str(exc))

            threads = [threading.Thread(target=_submitter, args=(i,)) for i in range(6)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            self.assertEqual(len(errors), 6)
            self.assertTrue(all("emergency_stop_refused" in e for e in errors))

    def test_04_audit_failure_prevents_emergency_stop_recovery(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            ctrl = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)
            ctrl.activate_stop(actor="OPERATOR", reason="halt", correlation_id="c-halt")
            self.assertTrue(ctrl.read_state().stopped)

            # Force audit store failure during recovery
            def _broken_append(**_kwargs):
                raise RuntimeError("audit_disk_full")

            audit.append_event = _broken_append  # type: ignore[method-assign]
            with self.assertRaises(EmergencyStopError) as ctx:
                ctrl.authorize_recovery(
                    actor="OWNER_1",
                    actor_type="HUMAN_OWNER",
                    reason="resume",
                    correlation_id="c-rec-fail",
                )
            self.assertIn("emergency_stop_recovery_audit_failed", str(ctx.exception))
            # Stop MUST still be active!
            self.assertTrue(ctrl.read_state().stopped)


class P51EncryptionAndStaticIpTests(unittest.TestCase):
    def test_05_aes256_gcm_roundtrip_tamper_wrong_key_and_missing_kms_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="p5_1_test",
                actor="SYSTEM",
                correlation_id="enc-1",
                payload={"check": "roundtrip"},
            )
            manifest = AuditBackupManager().create_backup(audit, tmp_dir / "backups")
            backup_db = Path(manifest["backup_file"])
            manifest_path = backup_db.with_suffix(".manifest.json")

            # Missing KMS key_id fails closed
            with self.assertRaises(AuditBackupError):
                Aes256GcmBackupEncryptor(OffHostEncryptionPolicy(require_encryption=True, key_id=None))

            policy = OffHostEncryptionPolicy(require_encryption=True, key_id="synthetic-test-key-01")
            enc = Aes256GcmBackupEncryptor(policy)
            synthetic_key = os.urandom(32)
            wrong_key = os.urandom(32)

            # Missing / invalid key length fails closed
            bundle_path = tmp_dir / "offhost" / "audit.sqlite.enc"
            with self.assertRaises(AuditBackupError):
                enc.encrypt_backup(backup_db, manifest_path, bundle_path, key=None)
            with self.assertRaises(AuditBackupError):
                enc.encrypt_backup(backup_db, manifest_path, bundle_path, key=b"short")

            bundle = enc.encrypt_backup(backup_db, manifest_path, bundle_path, key=synthetic_key)
            meta_path = Path(bundle.metadata_path)
            meta_text = meta_path.read_text(encoding="utf-8")
            self.assertNotIn(synthetic_key.hex(), meta_text)

            # Valid round-trip decrypt + verify
            restored_db = tmp_dir / "restored" / "audit.sqlite"
            report = enc.decrypt_and_verify_backup(
                bundle_path, meta_path, restored_db, key=synthetic_key
            )
            self.assertTrue(report.valid)

            # Wrong key fails closed
            with self.assertRaises(AuditBackupError):
                enc.decrypt_and_verify_backup(
                    bundle_path, tmp_dir / "restored" / "bad1.sqlite", restored_db, key=wrong_key
                )

            # Tag tampering (last byte) fails closed
            raw = bytearray(bundle_path.read_bytes())
            raw[-1] ^= 0xFF
            tampered_tag = tmp_dir / "offhost" / "tampered_tag.enc"
            tampered_tag.write_bytes(bytes(raw))
            with self.assertRaises(AuditBackupError):
                enc.decrypt_and_verify_backup(
                    tampered_tag, meta_path, tmp_dir / "restored" / "bad2.sqlite", key=synthetic_key
                )

            # Ciphertext modification (first byte) fails closed
            raw2 = bytearray(bundle_path.read_bytes())
            raw2[0] ^= 0xFF
            tampered_ct = tmp_dir / "offhost" / "tampered_ct.enc"
            tampered_ct.write_bytes(bytes(raw2))
            with self.assertRaises(AuditBackupError):
                enc.decrypt_and_verify_backup(
                    tampered_ct, meta_path, tmp_dir / "restored" / "bad3.sqlite", key=synthetic_key
                )

            # Corrupt manifest before encryption fails closed
            bad_manifest = tmp_dir / "backups" / "bad.manifest.json"
            bad_m = json.loads(manifest_path.read_text(encoding="utf-8"))
            bad_m["sha256"] = "0" * 64
            bad_manifest.write_text(json.dumps(bad_m), encoding="utf-8")
            with self.assertRaises(AuditBackupError):
                enc.encrypt_backup(backup_db, bad_manifest, tmp_dir / "offhost" / "bad.enc", key=synthetic_key)

    def test_06_static_ip_required_and_execution_path_safety_gates(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        self.assertEqual(broker_execution_status(), "disabled")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            # Missing verifier fails closed when require_static_ip=True
            gw_missing_ip = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "l1.sqlite"),
                MockKiteAdapter(),
                static_ip_verifier=None,
                require_static_ip=True,
            )
            with self.assertRaises(ExecutionGatewayError) as ctx1:
                gw_missing_ip.submit(_make_auth("tr-ip-missing"))
            self.assertIn("static_ip_verifier_required", str(ctx1.exception))
            with self.assertRaises(ExecutionGatewayError) as ctx2:
                gw_missing_ip.admit_modify_order(client_order_id="m1", exchange="NFO")
            self.assertIn("static_ip_verifier_required", str(ctx2.exception))
            with self.assertRaises(ExecutionGatewayError) as ctx3:
                gw_missing_ip.admit_cancel_order(client_order_id="c1", exchange="NFO")
            self.assertIn("static_ip_verifier_required", str(ctx3.exception))

            # Mismatched static IP fails closed on submit, modify, and cancel
            mismatch = StaticIpVerificationService(
                StaticIpConfig(primary_ip="203.0.113.10"),
                ip_lookup_fn=lambda: "198.51.100.44",
            )
            gw_mismatch = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "l2.sqlite"),
                MockKiteAdapter(),
                static_ip_verifier=mismatch,
                require_static_ip=True,
            )
            with self.assertRaises(ExecutionGatewayError) as ctx4:
                gw_mismatch.submit(_make_auth("tr-ip-bad"))
            self.assertIn("static_ip_refused", str(ctx4.exception))
            with self.assertRaises(ExecutionGatewayError):
                gw_mismatch.admit_modify_order(client_order_id="m2", exchange="NFO")
            with self.assertRaises(ExecutionGatewayError):
                gw_mismatch.admit_cancel_order(client_order_id="c2", exchange="NFO")

        # Read-only broker client does not expose order mutation methods
        for forbidden in ("place_order", "modify_order", "cancel_order"):
            self.assertFalse(hasattr(KiteBrokerReadClient, forbidden))


if __name__ == "__main__":
    unittest.main()
