"""Focused tests for QORVEX Task 09B: Audit Infrastructure & AI/Strategy Governance."""

from __future__ import annotations

from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.compliance import (
    AUDIT_EVENT_TYPES,
    AuditBackupError,
    AuditBackupManager,
    AuditRetentionPolicy,
    AuditTrailError,
    AuditTrailStore,
    GovernanceError,
    StrategyGovernanceRegistry,
    compute_config_fingerprint,
)
from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.authorisation import AuthorisationError, refuse_llm_authorisation


class AuditInfrastructureTests(unittest.TestCase):
    def test_append_only_hash_chain_and_read_only_export(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = AuditTrailStore(root / "audit.sqlite")
            e1 = store.append_event(
                event_type="DECISION_GENERATED",
                source="trade_decision_engine",
                actor="SYSTEM",
                correlation_id="dec-001",
                payload={"final_decision": "REJECTED", "reason": "STALE"},
            )
            e2 = store.append_event(
                event_type="RISK_DECISION",
                source="operational_risk_guard",
                actor="SYSTEM",
                correlation_id="dec-001",
                payload={"status": "APPROVED"},
            )
            self.assertEqual(e1.seq, 1)
            self.assertEqual(e1.prev_hash, "GENESIS")
            self.assertEqual(e2.seq, 2)
            self.assertEqual(e2.prev_hash, e1.event_hash)

            report = store.verify_integrity()
            self.assertTrue(report.valid)
            self.assertEqual(report.event_count, 2)
            self.assertEqual(report.latest_hash, e2.event_hash)

            # Append-only SQLite triggers forbid UPDATE and DELETE
            with closing(sqlite3.connect(store.db_path)) as conn:
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("UPDATE compliance_audit_events SET actor='HACKER' WHERE seq=1")
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("DELETE FROM compliance_audit_events WHERE seq=1")

            # Reject Kite market-data payloads and naive timestamps
            with self.assertRaises(AuditTrailError):
                store.append_event(
                    event_type="DECISION_GENERATED",
                    source="test",
                    actor="SYSTEM",
                    correlation_id="c2",
                    payload={"ticks": [{"ltp": 25800}]},
                )
            with self.assertRaises(AuditTrailError):
                store.append_event(
                    event_type="DECISION_GENERATED",
                    source="test",
                    actor="SYSTEM",
                    correlation_id="c3",
                    payload={"ok": True},
                    occurred_at=datetime(2026, 12, 20, 12, 0),
                )

            # Export preserves hashes and timestamps
            manifest = store.export_audit_bundle(root / "export" / "audit.jsonl")
            self.assertEqual(manifest["event_count"], 2)
            self.assertTrue(manifest["excludes_kite_market_data"])
            self.assertEqual(manifest["latest_hash"], e2.event_hash)

    def test_tamper_missing_and_reordered_event_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "audit.sqlite"
            store = AuditTrailStore(db)
            store.append_event(
                event_type="OPERATOR_APPROVAL",
                source="risk_ui",
                actor="OWNER",
                correlation_id="r-1",
                payload={"approved": True},
            )
            store.append_event(
                event_type="CONFIGURATION_CHANGE",
                source="risk_ui",
                actor="OWNER",
                correlation_id="r-2",
                payload={"field": "per_trade_risk"},
            )
            # Bypass trigger intentionally in test to simulate offline file tampering
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("DROP TRIGGER trg_audit_no_update")
                conn.execute("DROP TRIGGER trg_audit_no_delete")
                conn.execute("UPDATE compliance_audit_events SET payload_json='{\"tampered\":true}' WHERE seq=1")
                conn.commit()
            rep_tamper = store.verify_integrity()
            self.assertFalse(rep_tamper.valid)
            self.assertTrue(any("payload_tampered:seq=1" in i for i in rep_tamper.issues))

            # Missing / reordered seq detection
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("DELETE FROM compliance_audit_events WHERE seq=1")
                conn.commit()
            rep_gap = store.verify_integrity()
            self.assertFalse(rep_gap.valid)
            self.assertTrue(any("seq_gap_or_reorder" in i for i in rep_gap.issues))

    def test_backup_integrity_recovery_failure_alert_and_retention(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = AuditTrailStore(root / "audit.sqlite")
            now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
            store.append_event(
                event_type="EMERGENCY_CONTROL",
                source="manual_stop",
                actor="OWNER",
                correlation_id="stop-1",
                payload={"action": "HALT"},
                occurred_at=now - timedelta(days=2000),
            )
            store.append_event(
                event_type="COMPLIANCE_DECISION",
                source="compliance",
                actor="SYSTEM",
                correlation_id="cmp-1",
                payload={"ok": True},
                occurred_at=now - timedelta(days=10),
            )

            # Retention policy (5 years = 1825 days, excludes Kite market data)
            policy = AuditRetentionPolicy(retention_days=1825)
            ret = policy.evaluate_records(store.list_events(), as_of=now)
            self.assertEqual(ret["total_events"], 2)
            self.assertEqual(ret["retained_events"], 1)
            self.assertEqual(ret["eligible_for_archival_purge"], 1)
            self.assertEqual(ret["expired_seqs"], (1,))
            self.assertTrue(ret["excludes_kite_market_data"])

            alerts: list[str] = []
            mgr = AuditBackupManager(on_failure=alerts.append)
            manifest = mgr.create_backup(store, root / "backups")
            backup_path = Path(manifest["backup_file"])
            self.assertTrue(mgr.verify_backup(backup_path).valid)

            # Recovery into fresh DB path
            restored = root / "restored" / "audit.sqlite"
            restored_rep = mgr.restore_backup(backup_path, restored)
            self.assertTrue(restored_rep.valid)
            self.assertEqual(restored_rep.event_count, 2)

            # Corrupt backup triggers failure alert and raises AuditBackupError
            backup_path.write_bytes(b"corrupt")
            with self.assertRaises(AuditBackupError):
                mgr.verify_backup(backup_path)
            self.assertTrue(any("backup_sha256_mismatch" in a for a in alerts))


class AiAndStrategyGovernanceTests(unittest.TestCase):
    def test_version_lifecycle_anti_self_approval_rollback_and_risk_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            audit = AuditTrailStore(root / "audit.sqlite")
            reg = StrategyGovernanceRegistry(root / "gov.sqlite", audit_store=audit)

            cfg_v1 = {"timeframe": "5m", "min_strength": "0.60"}
            cfg_v2 = {"timeframe": "5m", "min_strength": "0.70"}
            self.assertEqual(
                compute_config_fingerprint(cfg_v1),
                compute_config_fingerprint({"min_strength": "0.60", "timeframe": "5m"}),
            )

            v1 = reg.register_version(
                strategy_id="nifty_index_trend",
                strategy_version="1.0.0",
                strategy_config=cfg_v1,
                code_release_id="17e3802",
                actor="OWNER",
                ai_provider="gemini",
                model_id="gemini-2.5-pro",
                prompt_or_policy_version="policy-v1",
            )
            self.assertEqual(v1.deployment_status, "DRAFT")

            # Cannot deploy unapproved or unvalidated version
            with self.assertRaises(GovernanceError):
                reg.deploy_version(v1.version_id, actor="OWNER")

            # Validation failure returns to DRAFT and blocks approval
            reg.start_validation(v1.version_id, actor="SYSTEM")
            v1_fail = reg.record_validation_result(
                v1.version_id, passed=False, evidence_refs=["backtest_fail.json"], actor="SYSTEM"
            )
            self.assertEqual(v1_fail.validation_status, "FAILED")
            self.assertEqual(v1_fail.deployment_status, "DRAFT")
            with self.assertRaises(GovernanceError):
                reg.approve_version(v1.version_id, actor="OWNER", actor_type="HUMAN_OWNER")

            # Validated pass -> human approval works; AI self-approval is refused
            reg.start_validation(v1.version_id, actor="SYSTEM")
            v1_val = reg.record_validation_result(
                v1.version_id, passed=True, evidence_refs=["backtest_v1.json"], actor="SYSTEM"
            )
            self.assertEqual(v1_val.deployment_status, "VALIDATED")
            with self.assertRaises(GovernanceError):
                reg.approve_version(v1.version_id, actor="gemini-2.5-pro", actor_type="AI_SYSTEM")
            with self.assertRaises(GovernanceError):
                reg.approve_version(v1.version_id, actor="gemini-2.5-pro", actor_type="HUMAN_OWNER")

            v1_app = reg.approve_version(v1.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
            self.assertEqual(v1_app.deployment_status, "APPROVED")
            v1_dep = reg.deploy_version(v1.version_id, actor="OWNER")
            self.assertEqual(v1_dep.deployment_status, "DEPLOYED")
            self.assertEqual(reg.assert_live_eligible(v1.version_id).version_id, v1.version_id)

            # Register, validate, approve, and deploy v2 -> retires v1 without deleting it
            v2 = reg.register_version(
                strategy_id="nifty_index_trend",
                strategy_version="2.0.0",
                strategy_config=cfg_v2,
                code_release_id="17e3802-v2",
                actor="OWNER",
            )
            reg.start_validation(v2.version_id, actor="SYSTEM")
            reg.record_validation_result(v2.version_id, passed=True, evidence_refs=["backtest_v2.json"], actor="SYSTEM")
            reg.approve_version(v2.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
            reg.deploy_version(v2.version_id, actor="OWNER")
            self.assertEqual(reg.get_version(v1.version_id).deployment_status, "RETIRED")
            self.assertEqual(reg.get_version(v2.version_id).deployment_status, "DEPLOYED")

            # Rollback to v1 retires v2 and restores v1 while preserving both historical rows
            rb = reg.rollback_to_version(v1.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
            self.assertEqual(rb.deployment_status, "DEPLOYED")
            self.assertEqual(rb.rollback_from_version_id, v2.version_id)
            self.assertEqual(reg.get_version(v2.version_id).deployment_status, "RETIRED")
            self.assertEqual(len(reg.list_versions(strategy_id="nifty_index_trend")), 2)

            # LLM output still cannot create order authorisation and execution gates stay disabled
            with self.assertRaises(AuthorisationError):
                refuse_llm_authorisation(strategy_version=v1.version_id)
            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())
            self.assertTrue(audit.verify_integrity().valid)


if __name__ == "__main__":
    unittest.main()
