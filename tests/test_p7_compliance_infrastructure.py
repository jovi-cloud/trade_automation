"""QORVEX P7: Independent Compliance Infrastructure Hardening tests."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from src.compliance import (
    STATUS_FAILED,
    STATUS_NOT_CONFIGURED,
    STATUS_PENDING_EXTERNAL_CONFIRMATION,
    STATUS_VERIFIED,
    AuditBackupError,
    AuditBackupManager,
    AuditBackupScheduler,
    AuditRetentionPolicy,
    AuditTrailStore,
    CentralOrderRateController,
    EmergencyStopController,
    KmsError,
    LocalIsolatedOffHostTarget,
    LocalTestKeyManager,
    OffHostEncryptionPolicy,
    StaticIpConfig,
    StaticIpVerificationService,
    StrategyGovernanceRegistry,
    UnconfiguredKmsProvider,
    build_compliance_health_report,
)
from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled


class P7KmsAndOffHostDrTests(unittest.TestCase):
    def test_01_kms_abstraction_rotation_and_no_plaintext_audit_leak(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            unconf = UnconfiguredKmsProvider()
            self.assertFalse(unconf.is_available())
            self.assertFalse(unconf.is_production_kms())
            with self.assertRaises(KmsError):
                unconf.get_active_key()

            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            kms = LocalTestKeyManager(key_id="qorvex-test-key", audit_store=audit)
            self.assertTrue(kms.is_available())
            self.assertFalse(kms.is_production_kms())

            k1, m1 = kms.get_active_key(correlation_id="k1")
            self.assertEqual(len(k1), 32)
            self.assertEqual(m1.version, "v1")
            self.assertTrue(m1.is_test_key)

            m2 = kms.rotate_key(correlation_id="k-rot")
            self.assertEqual(m2.version, "v2")
            k2, _ = kms.get_active_key(correlation_id="k2")
            self.assertNotEqual(k1, k2)

            # Old version remains retrievable for historical backup decryption
            k1_again, m1_again = kms.get_key("qorvex-test-key", "v1", correlation_id="k1-old")
            self.assertEqual(k1_again, k1)
            self.assertFalse(m1_again.active)

            # Ensure no plaintext key material leaked into audit trail
            events = audit.list_events(event_type="COMPLIANCE_DECISION")
            self.assertGreaterEqual(len(events), 4)
            serialized = json.dumps([e.payload for e in events])
            self.assertNotIn(k1.hex(), serialized)
            self.assertNotIn(k2.hex(), serialized)

    def test_02_dr_workflow_all_14_cases_and_non_destructive_restore(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="p7_dr_test",
                actor="SYSTEM",
                correlation_id="dr-1",
                payload={"step": "seed"},
            )
            kms = LocalTestKeyManager(key_id="dr-key", audit_store=audit)
            target_dir = tmp_dir / "offhost_store"
            target = LocalIsolatedOffHostTarget(
                target_dir,
                kms=kms,
                retention_policy=AuditRetentionPolicy(retention_days=1825),
                audit_store=audit,
                max_retries=2,
                fail_first_n_attempts=1,  # Case 10: interrupted upload retries & succeeds
            )

            # Cases 1-6 & 10: Backup -> Encrypted upload (with retry) -> Download -> Decrypt -> Verify -> Restore
            manifest = AuditBackupManager().create_backup(audit, tmp_dir / "local_backups")
            bkp_db = Path(manifest["backup_file"])
            man_path = bkp_db.with_suffix(".manifest.json")
            rec = target.upload_encrypted_bundle(bkp_db, man_path, backup_version_id="v-dr-001")
            self.assertEqual(target.upload_attempts, 2)
            self.assertEqual(rec["retention_days"], 1825)
            self.assertFalse(rec["worm_enforced"])

            # Rotate key AFTER upload, then restore using historical key version (Case 14: new target instance)
            kms.rotate_key(correlation_id="dr-rot")
            restored_db = tmp_dir / "restored" / "audit_restored.sqlite"
            restarted_target = LocalIsolatedOffHostTarget(target_dir, kms=kms)
            rep = restarted_target.download_and_restore("v-dr-001", restored_db)
            self.assertTrue(rep.valid)
            self.assertEqual(AuditTrailStore(restored_db).verify_integrity().event_count, manifest["event_count"])

            # Case 13: Duplicate backup version refused
            with self.assertRaises(AuditBackupError):
                target.upload_encrypted_bundle(bkp_db, man_path, backup_version_id="v-dr-001")

            # Case 7: Wrong encryption key cannot corrupt existing destination DB
            wrong_kms = LocalTestKeyManager(key_id="dr-key")
            pre_bytes = restored_db.read_bytes()
            with self.assertRaises(AuditBackupError):
                restarted_target.download_and_restore(
                    "v-dr-001", restored_db, kms=wrong_kms, overwrite=True
                )
            self.assertEqual(restored_db.read_bytes(), pre_bytes)

            # Case 8: Corrupt backup bundle fails without corrupting existing DB
            bundle_file = Path(rec["bundle_path"])
            orig_ct = bundle_file.read_bytes()
            bundle_file.write_bytes(bytes([orig_ct[0] ^ 0xFF]) + orig_ct[1:])
            with self.assertRaises(AuditBackupError):
                restarted_target.download_and_restore("v-dr-001", restored_db, overwrite=True)
            self.assertEqual(restored_db.read_bytes(), pre_bytes)
            bundle_file.write_bytes(orig_ct)

            # Case 9: Missing manifest fails closed
            with self.assertRaises(AuditBackupError):
                target.upload_encrypted_bundle(bkp_db, tmp_dir / "missing.manifest.json", backup_version_id="v-dr-002")

            # Case 11: Unavailable storage target fails closed
            target.available = False
            with self.assertRaises(AuditBackupError):
                target.upload_encrypted_bundle(bkp_db, man_path, backup_version_id="v-dr-003")
            target.available = True

            # Case 12: Missing KMS key fails closed
            unconf_target = LocalIsolatedOffHostTarget(target_dir, kms=UnconfiguredKmsProvider())
            with self.assertRaises(AuditBackupError):
                unconf_target.upload_encrypted_bundle(bkp_db, man_path, backup_version_id="v-dr-004")


class P7StaticIpAndHealthReportTests(unittest.TestCase):
    def test_03_static_ip_fingerprint_and_broker_whitelist_distinction(self) -> None:
        cfg = StaticIpConfig(primary_ip="203.0.113.10", secondary_ip="203.0.113.11")
        self.assertEqual(len(cfg.config_fingerprint()), 16)
        svc = StaticIpVerificationService(
            cfg,
            ip_lookup_fn=lambda: "203.0.113.10",
            broker_whitelist_confirmed=False,
        )
        res = svc.verify(correlation_id="p7-ip-1")
        self.assertTrue(res.ready)
        self.assertTrue(res.local_configured)
        self.assertFalse(res.broker_whitelist_confirmed)
        self.assertEqual(res.config_fingerprint, cfg.config_fingerprint())

        bad_svc = StaticIpVerificationService(cfg, ip_lookup_fn=lambda: "198.51.100.7")
        bad_res = bad_svc.verify(correlation_id="p7-ip-2")
        self.assertFalse(bad_res.ready)
        self.assertIn("198.51.100.7", bad_res.recovery_instruction)

    def test_04_compliance_health_report_honest_statuses_and_safety_gates(self) -> None:
        # Unconfigured report never claims VERIFIED
        empty_rep = build_compliance_health_report()
        self.assertEqual(empty_rep.audit_db_available, STATUS_NOT_CONFIGURED)
        self.assertEqual(empty_rep.kms_availability, STATUS_NOT_CONFIGURED)
        self.assertEqual(empty_rep.broker_whitelist_status, STATUS_PENDING_EXTERNAL_CONFIRMATION)
        self.assertFalse(empty_rep.execution_safety_gates["real_execution_available"])
        self.assertFalse(empty_rep.execution_safety_gates["order_mutation_enabled"])

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="p7_health_test",
                actor="SYSTEM",
                correlation_id="h-1",
                payload={"ok": True},
            )
            kms = LocalTestKeyManager(key_id="h-key", audit_store=audit)
            target = LocalIsolatedOffHostTarget(tmp_dir / "offhost", kms=kms, audit_store=audit)
            sched = AuditBackupScheduler(audit, tmp_dir / "backups", off_host_target=target)
            sched.run_once(now=datetime.now(timezone.utc))

            sip_cfg = StaticIpConfig(primary_ip="203.0.113.10")
            sip_svc = StaticIpVerificationService(sip_cfg, ip_lookup_fn=lambda: "203.0.113.10")
            estop = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)
            gov = StrategyGovernanceRegistry(tmp_dir / "gov.sqlite", audit_store=audit)
            rc = CentralOrderRateController(db_path=tmp_dir / "rc.sqlite", audit_store=audit)

            rep = build_compliance_health_report(
                audit_store=audit,
                backup_scheduler=sched,
                encryption_policy=OffHostEncryptionPolicy(key_id="h-key"),
                kms_provider=kms,
                off_host_target=target,
                retention_policy=AuditRetentionPolicy(retention_days=1825),
                static_ip_config=sip_cfg,
                static_ip_verifier=sip_svc,
                broker_whitelist_confirmed=False,
                emergency_stop=estop,
                governance_registry=gov,
                rate_controller=rc,
            )
            self.assertEqual(rep.audit_db_available, STATUS_VERIFIED)
            self.assertEqual(rep.audit_integrity, STATUS_VERIFIED)
            self.assertEqual(rep.backup_integrity, STATUS_VERIFIED)
            self.assertEqual(rep.retention_configuration, STATUS_VERIFIED)
            self.assertEqual(rep.outbound_ip_verification, STATUS_VERIFIED)
            self.assertEqual(rep.emergency_stop_status, STATUS_VERIFIED)
            # Test KMS & test off-host target MUST NOT be reported as production VERIFIED
            self.assertEqual(rep.kms_availability, STATUS_NOT_CONFIGURED)
            self.assertEqual(rep.off_host_target_availability, STATUS_NOT_CONFIGURED)
            self.assertEqual(rep.broker_whitelist_status, STATUS_PENDING_EXTERNAL_CONFIRMATION)

            # Activating emergency stop flips emergency_stop_status to FAILED
            estop.activate_stop(actor="OPERATOR", reason="test_halt", correlation_id="h-stop")
            rep_stopped = build_compliance_health_report(emergency_stop=estop)
            self.assertEqual(rep_stopped.emergency_stop_status, STATUS_FAILED)

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
