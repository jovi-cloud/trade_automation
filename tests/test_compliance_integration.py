"""Integration tests for QORVEX Task 09B.1: Audit & Governance Integration."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.compliance import (
    AuditBackupManager,
    AuditTrailError,
    AuditTrailStore,
    GovernanceError,
    StrategyGovernanceRegistry,
    default_audit_db_path,
)
from src.desk_ops.live_paper_app import LivePaperAppPaths, LivePaperApplication
from src.desk_ops.nifty_intelligence import NiftyIntelligenceReport
from src.desk_ops.trade_decision_engine import DECISION_QUALIFIED, DECISION_REJECTED, run_trade_decision_cycle
from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.broker_models import BrokerReadSnapshot
from src.execution.ledger import BrokerOrderLedger
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.reconciliation import OrderReconciliationEngine

IST = ZoneInfo("Asia/Kolkata")


def _valid_desk_config(path: Path) -> None:
    payload = {
        "owner_approved": True,
        "environment": "PAPER_LIVE_DATA",
        "stop_freshness_seconds": 300,
        "max_underlying_age_seconds": 120,
        "max_quote_age_seconds": 10,
        "max_collector_evidence_age_seconds": 120,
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
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _fresh_bullish_intel(now: datetime) -> NiftyIntelligenceReport:
    return NiftyIntelligenceReport(
        assessed_at=now,
        available=True,
        source="POSTGRES_NIFTY_OPS",
        freshness_1m="FRESH",
        freshness_5m="FRESH",
        last_1m_at=now.isoformat(),
        last_5m_at=now.isoformat(),
        last_close=25850.0,
        bias="BULLISH",
        strength=0.80,
        trend="UPTREND",
        momentum="POSITIVE",
        momentum_pct=0.25,
        volatility_pct=0.18,
        support=25750.0,
        resistance=25950.0,
        vwap=None,
        sentiment="UNAVAILABLE",
        strategy_assessment="QUALIFIED_INDEX_SETUP",
        candidate_status="QUALIFIED",
        rejection_reason=None,
        warnings=(),
        quality="OK",
        error=None,
    )


class ComplianceIntegrationTests(unittest.TestCase):
    def test_decision_workflow_risk_rejection_polling_dedup_and_governance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jpath = root / "data" / "paper_session.sqlite"
            dpath = root / "desk_config.json"
            _valid_desk_config(dpath)
            now = datetime(2026, 12, 21, 10, 15, tzinfo=IST)
            intel = _fresh_bullish_intel(now)

            gov = StrategyGovernanceRegistry(root / "data" / "gov.sqlite")
            # Live-mode governance gate fails closed when no approved+deployed version exists
            with self.assertRaises(GovernanceError):
                run_trade_decision_cycle(
                    journal_path=jpath,
                    desk_config_path=dpath,
                    now=now,
                    intel=intel,
                    record=True,
                    governance_registry=gov,
                    require_approved_for_live=True,
                )

            # Register, validate, approve, and deploy strategy version
            ver = gov.register_version(
                strategy_id="nifty_index_decision_v1",
                strategy_version="1.2.0",
                strategy_config={"timeframe": "5m", "min_strength": "0.60"},
                code_release_id="17e3802",
                actor="OWNER",
            )
            gov.start_validation(ver.version_id, actor="SYSTEM")
            gov.record_validation_result(ver.version_id, passed=True, evidence_refs=["val.json"], actor="SYSTEM")
            gov.approve_version(ver.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
            gov.deploy_version(ver.version_id, actor="OWNER")

            # 1. Qualified decision workflow writes 3 audit events with strategy version metadata
            dec, _ = run_trade_decision_cycle(
                journal_path=jpath,
                desk_config_path=dpath,
                now=now,
                intel=intel,
                record=True,
                governance_registry=gov,
                require_approved_for_live=True,
            )
            self.assertIn(dec.final_decision, (DECISION_QUALIFIED, "WAIT"))
            self.assertEqual(dec.risk_status, "APPROVED")
            self.assertEqual(dec.strategy_version, "1.2.0")
            self.assertEqual(dec.strategy_version_id, ver.version_id)
            self.assertIsNotNone(dec.config_fingerprint)

            audit_path = default_audit_db_path(jpath)
            self.assertTrue(audit_path.exists())
            store = AuditTrailStore(audit_path)
            events = store.list_events()
            self.assertEqual(len(events), 3)
            self.assertEqual(
                [e.event_type for e in events],
                ["DECISION_GENERATED", "RISK_DECISION", "DECISION_ACCEPTED_OR_REJECTED"],
            )
            self.assertEqual(events[0].payload["strategy_version_id"], ver.version_id)

            # 2. Repeated polling (record=False and duplicate record=True) produces 0 duplicate events
            run_trade_decision_cycle(
                journal_path=jpath,
                desk_config_path=dpath,
                now=now,
                intel=intel,
                record=False,
                governance_registry=gov,
            )
            run_trade_decision_cycle(
                journal_path=jpath,
                desk_config_path=dpath,
                now=now,
                intel=intel,
                record=True,
                governance_registry=gov,
            )
            self.assertEqual(len(store.list_events()), 3)

            # 3. Risk rejection (missing desk_config) on a new candle timestamp records rejection events
            now2 = datetime(2026, 12, 21, 10, 20, tzinfo=IST)
            dec_rej, _ = run_trade_decision_cycle(
                journal_path=jpath,
                desk_config_path=root / "missing_desk_config.json",
                now=now2,
                intel=_fresh_bullish_intel(now2),
                record=True,
                governance_registry=gov,
            )
            self.assertIn(dec_rej.risk_status, ("REJECTED", "UNAVAILABLE"))
            events2 = store.list_events()
            self.assertEqual(len(events2), 6)
            self.assertIn(events2[-2].payload["risk_status"], ("REJECTED", "UNAVAILABLE"))
            self.assertTrue(store.verify_integrity().valid)

            # 4. Audit DB failure fails closed
            with patch.object(store, "append_event", side_effect=AuditTrailError("disk_full")):
                now3 = datetime(2026, 12, 21, 10, 25, tzinfo=IST)
                with self.assertRaises(AuditTrailError):
                    run_trade_decision_cycle(
                        journal_path=jpath,
                        desk_config_path=dpath,
                        now=now3,
                        intel=_fresh_bullish_intel(now3),
                        record=True,
                        audit_store=store,
                    )

    def test_paper_app_config_approval_reconciliation_and_backup_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            jpath = root / "data" / "paper_session.sqlite"
            dpath = root / "desk_config.json"
            _valid_desk_config(dpath)

            app = LivePaperApplication(paths=LivePaperAppPaths(journal=jpath, desk_config=dpath))
            app.save_risk_profile(json.loads(dpath.read_text(encoding="utf-8")))
            app.confirm_risk_profile()

            ledger = BrokerOrderLedger(root / "data" / "ledger.sqlite")
            try:
                store = AuditTrailStore(default_audit_db_path(jpath))
                recon = OrderReconciliationEngine(ledger, audit_store=store)
                rep = recon.reconcile_snapshot(BrokerReadSnapshot(complete=True, orders=(), trades=(), positions=()))
                self.assertTrue(rep.matched)
            finally:
                ledger.close()

            events = store.list_events()
            self.assertEqual(
                [e.event_type for e in events],
                ["CONFIGURATION_CHANGE", "OPERATOR_APPROVAL", "RECONCILIATION_RESULT"],
            )
            self.assertTrue(store.verify_integrity().valid)

            # Backup & recovery of live workflow audit DB
            mgr = AuditBackupManager()
            manifest = mgr.create_backup(store, root / "backups")
            restored_rep = mgr.restore_backup(Path(manifest["backup_file"]), root / "restored" / "audit.sqlite")
            self.assertTrue(restored_rep.valid)
            self.assertEqual(restored_rep.event_count, 3)

            self.assertFalse(REAL_EXECUTION_AVAILABLE)
            self.assertFalse(order_mutation_enabled())

    def test_gateway_audit_idempotency_fail_closed_and_governance_enforcement(self) -> None:
        from datetime import timedelta
        from src.execution.authorisation import INTENT_ENTRY, SIDE_BUY, build_order_authorisation
        from src.execution.gateway import ExecutionGateway, ExecutionGatewayError
        from src.execution.mock_kite import MockKiteAdapter
        from src.operational_risk import option_sizing as sz

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger_path = root / "data" / "broker_ledger.sqlite"
            ledger = BrokerOrderLedger(ledger_path)
            gov = StrategyGovernanceRegistry(root / "data" / "gov.sqlite")
            try:
                draft = gov.register_version(
                    strategy_id="nifty_index_decision_v1",
                    strategy_version="2.0.0",
                    strategy_config={"k": "v"},
                    code_release_id="17e3802",
                    actor="OWNER",
                )
                adapter = MockKiteAdapter()
                # Unapproved version is blocked by ExecutionGateway
                gw_unapproved = ExecutionGateway(
                    ledger,
                    adapter,
                    governance_registry=gov,
                    strategy_version_id=draft.version_id,
                    require_governance=True,
                )
                now = datetime(2026, 12, 21, 10, 0, tzinfo=IST)
                sizing = sz.SizingDecision(
                    approved=True,
                    reason_code="OK",
                    reason_detail="OK",
                    candidate_id="cand-gw-1",
                    symbol="NIFTY26DEC25800CE",
                    lots=1,
                    quantity=75,
                    per_lot_worst_loss=Decimal("750"),
                    worst_case_total_loss=Decimal("750"),
                    exposure=Decimal("7500"),
                )
                snap_path = root / "snap_desk_config.json"
                _valid_desk_config(snap_path)
                risk_snap = json.loads(snap_path.read_text(encoding="utf-8"))
                risk_snap["lots"] = 1
                risk_snap["quantity"] = 75
                auth = build_order_authorisation(
                    decision=sizing,
                    risk_snapshot=risk_snap,
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-gw-1",
                    created_at=now,
                )
                with self.assertRaises(ExecutionGatewayError):
                    gw_unapproved.submit(auth, now=now)

                # Approve and deploy version -> gateway resolves default_audit_db_path automatically
                gov.start_validation(draft.version_id, actor="SYSTEM")
                gov.record_validation_result(draft.version_id, passed=True, evidence_refs=["ev.json"], actor="SYSTEM")
                gov.approve_version(draft.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
                gov.deploy_version(draft.version_id, actor="OWNER")

                gw = ExecutionGateway(
                    ledger,
                    adapter,
                    governance_registry=gov,
                    strategy_version_id=draft.version_id,
                    require_governance=True,
                )
                out1 = gw.submit(auth, now=now)
                self.assertFalse(out1.idempotent_replay)
                # Replay does not create duplicate audit events
                out2 = gw.submit(auth, now=now)
                self.assertTrue(out2.idempotent_replay)

                store = AuditTrailStore(default_audit_db_path(ledger_path))
                events = store.list_events()
                self.assertEqual(
                    [e.event_type for e in events],
                    ["COMPLIANCE_DECISION", "EXECUTION_AUTHORISATION", "ORDER_TRADE_LIFECYCLE"],
                )
                self.assertEqual(events[1].payload["strategy_version_id"], draft.version_id)

                # Audit failure before adapter submit fails closed without calling adapter
                auth2 = build_order_authorisation(
                    decision=sizing,
                    risk_snapshot=risk_snap,
                    contract_id="NFO:NIFTY26DEC25800CE",
                    intent_type=INTENT_ENTRY,
                    side=SIDE_BUY,
                    trace_id="tr-gw-2",
                    created_at=now,
                )
                with patch.object(gw._audit, "append_event", side_effect=AuditTrailError("audit_io_fail")), \
                     patch.object(adapter, "submit") as spy_sub:
                    with self.assertRaises(ExecutionGatewayError):
                        gw.submit(auth2, now=now)
                    spy_sub.assert_not_called()
            finally:
                ledger.close()

    def test_concurrent_writers_reopen_scheduler_and_offhost_guard(self) -> None:
        import threading
        from datetime import timedelta
        from src.compliance import AuditBackupError, AuditBackupScheduler, UnconfiguredOffHostBackupTarget

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "data" / "compliance_audit.sqlite"
            store = AuditTrailStore(db_path)

            # Concurrent writers
            barrier = threading.Barrier(4)
            def writer(idx: int) -> None:
                barrier.wait()
                for j in range(3):
                    store.append_event(
                        event_type="COMPLIANCE_DECISION",
                        source=f"worker-{idx}",
                        actor="SYSTEM",
                        correlation_id=f"c-{idx}-{j}",
                        payload={"idx": idx, "j": j},
                    )

            threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(store.list_events()), 12)
            self.assertTrue(store.verify_integrity().valid)

            # Reopen preserves same DB and continues chain
            reopened = AuditTrailStore(db_path)
            e13 = reopened.append_event(
                event_type="OPERATOR_APPROVAL",
                source="reopen",
                actor="OWNER",
                correlation_id="c-reopen",
                payload={"ok": True},
            )
            self.assertEqual(e13.seq, 13)
            self.assertTrue(reopened.verify_integrity().valid)

            # Backup scheduler, age monitoring, failure alerts, and unconfigured off-host guard
            alerts: list[str] = []
            sched = AuditBackupScheduler(
                reopened,
                root / "backups",
                cadence_seconds=60.0,
                max_backup_age_seconds=300.0,
                on_failure=alerts.append,
            )
            h_missing = sched.check_backup_health()
            self.assertFalse(h_missing["healthy"])
            self.assertEqual(h_missing["status"], "MISSING")

            t0 = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
            sched.run_once(now=t0)
            self.assertTrue(sched.check_backup_health(now=t0 + timedelta(seconds=10))["healthy"])
            h_stale = sched.check_backup_health(now=t0 + timedelta(seconds=400))
            self.assertFalse(h_stale["healthy"])
            self.assertEqual(h_stale["status"], "STALE")

            sched_off = AuditBackupScheduler(
                reopened,
                root / "backups_off",
                on_failure=alerts.append,
                off_host_target=UnconfiguredOffHostBackupTarget(),
            )
            with self.assertRaises(AuditBackupError):
                sched_off.run_once(now=t0)
            self.assertTrue(any("off_host_backup_not_configured" in a for a in alerts))


if __name__ == "__main__":
    unittest.main()
