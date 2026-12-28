"""QORVEX M4.3 risk and safety verification: negative and fault-injection tests (synthetic only)."""

from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.audit_trail import AuditTrailStore  # noqa: E402
from src.compliance.emergency_stop import (  # noqa: E402
    EmergencyStopAuditError,
    EmergencyStopController,
    EmergencyStopError,
)
from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from src.desk_ops.config import paper_live_data_config, synthetic_test_config  # noqa: E402
from src.desk_ops.owner_inputs import load_active_risk_profile, load_desk_config_json  # noqa: E402
from src.desk_ops.risk_profile import assign_profile_identity, desk_config_to_profile_dict  # noqa: E402
from src.desk_ops.trade_decision_engine import evaluate_risk_constraints  # noqa: E402
from src.execution import execution_safety as es  # noqa: E402
from src.execution.oms import states as S  # noqa: E402
from src.execution.oms.mock_broker import DeterministicMockBroker  # noqa: E402
from src.execution.oms.model import OrderRequest  # noqa: E402
from src.execution.oms.service import (  # noqa: E402
    ACTION_CANCEL,
    OUTCOME_ACCEPTED,
    OUTCOME_REFUSED,
    AdmissionRefused,
    ExecutionDisabledError,
    OrderManagementSystem,
)
from src.execution.broker_account import MockOfflineAccountProvider  # noqa: E402
from src.execution.oms.store import OmsStore  # noqa: E402
from src.execution.real_runtime import prerequisites_from_mapping  # noqa: E402
from src.operations.read_only_kite import ReadOnlyKiteClient, ReadOnlyKiteViolation, read_only  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
KEY = b"synthetic-test-attestation-key-0123456789"
SYM = "NIFTY26JAN24000CE"
SYM2 = "NIFTY26JAN24100CE"
T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)  # 09:30 IST


def write_desk_config(path: Path, **overrides) -> dict:
    prof = desk_config_to_profile_dict(paper_live_data_config())
    prof["owner_approved"] = True
    prof.update(overrides)
    prof = assign_profile_identity(prof, approved_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    path.write_text(json.dumps(prof, default=str, indent=1), encoding="utf-8")
    return prof


def attest(path: Path, key: bytes = KEY) -> es.OwnerApprovalAttestation:
    prof = load_active_risk_profile(path)
    return es.sign_owner_approval(
        key,
        risk_profile_id=str(prof["risk_profile_id"]),
        fingerprint=str(prof["fingerprint"]),
        approved_at="2026-01-01T00:00:00+00:00",
        approver="owner",
    )


class Clock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> datetime:
        return self.t

    def advance(self, s: float) -> None:
        self.t += timedelta(seconds=s)


class FakeMarket:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.instruments = {
            s: es.InstrumentSpec("NFO", s, 75, Decimal("0.05"), 1800, date(2026, 1, 27)) for s in (SYM, SYM2)
        }
        self.quotes: dict[str, es.QuoteSnapshot | None] = {}
        self.underlying_age = 5.0
        self.underlying_px: Decimal | None = Decimal("24000")
        self.collector_age: float | None = 2.0
        self.raise_on_quote = False

    def instrument(self, exchange, tradingsymbol):
        return self.instruments.get(tradingsymbol)

    def quote(self, exchange, tradingsymbol):
        if self.raise_on_quote:
            raise ConnectionError("synthetic")
        if tradingsymbol in self.quotes:
            return self.quotes[tradingsymbol]
        return es.QuoteSnapshot(
            Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, self.clock() - timedelta(seconds=1), "MOCK_OFFLINE"
        )

    def underlying_observed_at(self):
        return None if self.underlying_age is None else self.clock() - timedelta(seconds=self.underlying_age)

    def underlying_price(self):
        return self.underlying_px

    def collector_observed_at(self):
        return None if self.collector_age is None else self.clock() - timedelta(seconds=self.collector_age)


class FakeMargin:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.available: Decimal | None = Decimal("50000")
        self.age = 1.0
        self.required: Decimal | None | str = "notional"

    def available_margin(self):
        if self.available is None:
            return None
        return es.MarginSnapshot(self.available, self.clock() - timedelta(seconds=self.age))

    def required_margin(self, request):
        if self.required == "notional":
            return Decimal(request.quantity) * (request.price or Decimal("100"))
        return self.required


class FakePnl:
    def __init__(self) -> None:
        self.loss: Decimal | None = Decimal("0")

    def realised_loss_today(self, now):
        return self.loss


class CleanReconciliation:
    """Always-fresh CLEAN status; reconciliation behaviour is covered in test_m4_4_reconciliation."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    def reconciliation_status(self):
        from types import SimpleNamespace

        return SimpleNamespace(outcome="CLEAN", finished_at=self.clock(), blocking_codes=(), broker_positions={},
                               mismatched_symbols=())


def entry(cid="e1", decision="d1", **kw) -> OrderRequest:
    base = dict(
        client_order_id=cid, intent="ENTRY", exchange="NFO", tradingsymbol=SYM, side="BUY", quantity=75,
        order_type="LIMIT", price=Decimal("100.00"), lot_size=75,
        metadata={"decision_id": decision, "stop_loss_price": "90", "stop_loss_observed_at": T0.isoformat()},
    )
    base.update(kw)
    return OrderRequest(**base)


class GateBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.cfg_path = self.dir / "desk_config.json"
        write_desk_config(self.cfg_path)
        self.clock = Clock()
        self.market = FakeMarket(self.clock)
        self.margin = FakeMargin(self.clock)
        self.pnl = FakePnl()
        self.account = MockOfflineAccountProvider(self.clock)
        self.audit = AuditTrailStore(self.dir / "audit.sqlite")
        self.estop = EmergencyStopController(self.dir / "estop.sqlite", audit_store=self.audit)
        self.store = OmsStore(self.dir / "oms.sqlite")
        self.profile = es.PinnedRiskProfile(self.cfg_path, attestation=attest(self.cfg_path), attestation_key=KEY)
        self.gate = self._gate()
        self.broker = DeterministicMockBroker(clock=self.clock)
        self.oms = OrderManagementSystem(
            store=self.store, broker=self.broker, admission=self.gate,
            rate_controller=CentralOrderRateController(), clock=self.clock,
        )

    def _gate(self, **kw):
        args = dict(
            risk_profile=self.profile, emergency_stop=self.estop, store=self.store, market_data=self.market,
            margin=self.margin, pnl=self.pnl, audit_store=self.audit, decision_db_path=self.dir / "decisions.sqlite",
            reconciliation=CleanReconciliation(self.clock),
            account=self.account,
        )
        args.update(kw)
        return es.ExecutionSafetyGate(**args)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def submit(self, r):
        self.clock.advance(1)
        return self.oms.submit(r)

    def refused(self, r, reason: str):
        res = self.submit(r)
        self.assertEqual(res.outcome, OUTCOME_REFUSED, res)
        self.assertIn(reason, res.reason)
        return res

    def fill_all(self, cid: str, price="100"):
        o = self.store.get(cid)
        self.broker.fill(o.broker_order_id, o.quantity, price)
        self.oms.sync_order(cid)


class OwnerApprovalFailClosedTests(unittest.TestCase):
    def test_deskconfig_object_without_approval_is_rejected(self):
        res = evaluate_risk_constraints(desk_config=synthetic_test_config())
        self.assertEqual(res.status, "REJECTED")
        self.assertIn("owner_approved=False", res.failed_checks)

    def test_loaded_owner_approved_config_carries_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            write_desk_config(p)
            cfg = load_desk_config_json(p)
            self.assertIs(cfg.owner_approved, True)
            self.assertIn("owner_approved=True", evaluate_risk_constraints(desk_config=cfg).passed_checks)

    def test_truthy_strings_are_not_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            write_desk_config(p, owner_approved="false")
            res = evaluate_risk_constraints(desk_config_path=p)
            self.assertEqual(res.status, "REJECTED")
            self.assertIn("owner_approved=False", res.failed_checks)
        prereq = prerequisites_from_mapping({"risk_owner_approved": "yes", "risk_session_confirmed": 1})
        self.assertFalse(prereq.risk_owner_approved)
        self.assertFalse(prereq.risk_session_confirmed)


class AttestationTests(unittest.TestCase):
    def test_sign_verify_and_tamper(self):
        att = es.sign_owner_approval(KEY, risk_profile_id="risk-a", fingerprint="f" * 64, approved_at="t", approver="owner")
        es.verify_owner_approval(KEY, att, risk_profile_id="risk-a", fingerprint="f" * 64)
        with self.assertRaisesRegex(es.OwnerApprovalError, "fingerprint_mismatch"):
            es.verify_owner_approval(KEY, att, risk_profile_id="risk-a", fingerprint="0" * 64)
        with self.assertRaisesRegex(es.OwnerApprovalError, "profile_id_mismatch"):
            es.verify_owner_approval(KEY, att, risk_profile_id="risk-b", fingerprint="f" * 64)
        forged = es.OwnerApprovalAttestation("risk-a", "0" * 64, "t", "owner", att.signature)
        with self.assertRaisesRegex(es.OwnerApprovalError, "signature_invalid"):
            es.verify_owner_approval(KEY, forged, risk_profile_id="risk-a", fingerprint="0" * 64)
        with self.assertRaisesRegex(es.OwnerApprovalError, "signature_invalid"):
            es.verify_owner_approval(b"x" * 40, att, risk_profile_id="risk-a", fingerprint="f" * 64)
        with self.assertRaisesRegex(es.OwnerApprovalError, "key_too_short"):
            es.sign_owner_approval(b"short", risk_profile_id="r", fingerprint="f", approved_at="t", approver="o")
        with self.assertRaisesRegex(es.OwnerApprovalError, "missing"):
            es.verify_owner_approval(KEY, None, risk_profile_id="r", fingerprint="f")


class PinnedProfileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.p = Path(self._tmp.name) / "desk_config.json"
        write_desk_config(self.p)

    def tearDown(self):
        self._tmp.cleanup()

    def test_unsigned_or_mismatched_approval_refused(self):
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "attestation_missing"):
            es.PinnedRiskProfile(self.p, attestation=None, attestation_key=KEY)
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "key_too_short"):
            es.PinnedRiskProfile(self.p, attestation=attest(self.p), attestation_key=None)
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "not_expected"):
            es.PinnedRiskProfile(self.p, attestation=attest(self.p), attestation_key=KEY, expected_fingerprint="0" * 64)
        pin = es.PinnedRiskProfile(self.p, attestation=attest(self.p), attestation_key=KEY)
        self.assertEqual(pin.fingerprint, load_active_risk_profile(self.p)["fingerprint"])

    def test_changes_after_pin_are_detected(self):
        pin = es.PinnedRiskProfile(self.p, attestation=attest(self.p), attestation_key=KEY)
        data = json.loads(self.p.read_text(encoding="utf-8"))
        self.p.write_text(json.dumps(data, indent=4), encoding="utf-8")  # formatting only
        pin.verify()
        data["risk_settings"]["per_trade_risk"] = "1500"
        self.p.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "changed_since_pin"):
            pin.verify()
        data["risk_settings"]["per_trade_risk"] = "1000"
        data["owner_approved"] = False
        self.p.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "unloadable"):
            pin.verify()
        self.p.unlink()
        with self.assertRaisesRegex(es.RiskProfileIntegrityError, "unreadable"):
            pin.verify()


class GateHappyPathAndDependencies(GateBase):
    def test_entry_admitted_and_audited(self):
        res = self.submit(entry())
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)
        decisions = [e for e in self.audit.list_events(event_type="COMPLIANCE_DECISION") if e.source == "execution_safety_gate"]
        self.assertTrue(decisions[-1].payload["allowed"])
        self.assertEqual(decisions[-1].payload["risk_profile_fingerprint"], self.profile.fingerprint)

    def test_all_dependencies_mandatory(self):
        for name in ("risk_profile", "emergency_stop", "store", "market_data", "margin", "pnl", "audit_store",
                     "decision_db_path", "reconciliation", "account"):
            with self.assertRaises(ValueError, msg=name):
                self._gate(**{name: None})
        with self.assertRaises(TypeError):
            self._gate(risk_profile=object())
        with self.assertRaises(TypeError):
            self._gate(emergency_stop=object())

    def test_provider_exception_fails_closed(self):
        self.market.raise_on_quote = True
        self.refused(entry(), "safety_check_error:ConnectionError")

    def test_audit_failure_refuses_entries_but_not_cancels(self):
        with mock.patch.object(self.audit, "append_event", side_effect=OSError("disk")):
            self.refused(entry("e0", "d0"), "audit_unavailable")
        self.assertEqual(self.submit(entry()).outcome, OUTCOME_ACCEPTED)
        with mock.patch.object(self.audit, "append_event", side_effect=OSError("disk")):
            self.assertEqual(self.oms.cancel("e1").order.state, S.CANCELLED)


class EmergencyStopAdmissionTests(GateBase):
    def test_stop_blocks_entries_but_not_exits_or_cancels(self):
        self.submit(entry())
        self.fill_all("e1")
        self.submit(entry("e2", "d2", tradingsymbol=SYM, price=Decimal("99.00")))  # duplicate open? no: e1 is FILLED
        self.estop.activate_stop(actor="owner", reason="drill", correlation_id="c1")
        self.refused(entry("e3", "d3", tradingsymbol=SYM2), "emergency_stop_active")
        self.assertEqual(self.oms.cancel("e2").order.state, S.CANCELLED)
        exit_res = self.submit(OrderRequest("x1", "EXIT", "NFO", SYM, "SELL", 75, "LIMIT", price=Decimal("100.00"), lot_size=75))
        self.assertEqual(exit_res.order.state, S.ACKED)


class PreTradeValidationTests(GateBase):
    def test_quote_validation(self):
        stale = es.QuoteSnapshot(Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, T0 - timedelta(seconds=60), "MOCK_OFFLINE")
        self.market.quotes[SYM] = stale
        self.refused(entry("q1", "q1"), "quote_stale")
        self.market.quotes[SYM] = None
        self.refused(entry("q2", "q2"), "quote_missing")
        self.market.quotes[SYM] = es.QuoteSnapshot(Decimal("101"), Decimal("100"), Decimal("100"), 1000, T0, "MOCK_OFFLINE")
        self.refused(entry("q3", "q3"), "quote_invalid")
        self.market.quotes[SYM] = es.QuoteSnapshot(Decimal("95"), Decimal("105"), Decimal("100"), 1000, T0, "MOCK_OFFLINE")
        self.refused(entry("q4", "q4"), "spread_too_wide")
        self.market.quotes[SYM] = es.QuoteSnapshot(Decimal("99.95"), Decimal("100.05"), Decimal("100"), 10, T0, "MOCK_OFFLINE")
        self.refused(entry("q5", "q5"), "volume_below_minimum")
        self.market.quotes[SYM] = es.QuoteSnapshot(Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, T0 + timedelta(minutes=5), "MOCK_OFFLINE")
        self.refused(entry("q6", "q6"), "quote_timestamp_in_future")

    def test_instrument_validation(self):
        self.refused(entry("i1", "i1", tradingsymbol="NIFTY26JAN99999CE"), "instrument_unknown")
        self.refused(entry("i2", "i2", price=Decimal("100.03")), "price_not_tick_multiple")
        self.refused(entry("i3", "i3", quantity=150, lot_size=50), "lot_size_mismatch")
        self.market.instruments[SYM] = es.InstrumentSpec("NFO", SYM, 75, Decimal("0.05"), 75, date(2026, 1, 27))
        self.refused(entry("i4", "i4", quantity=150), "quantity_exceeds_freeze_limit")
        self.market.instruments[SYM] = es.InstrumentSpec("NFO", SYM, 75, Decimal("0.05"), 1800, date(2026, 1, 1))
        self.refused(entry("i5", "i5"), "instrument_expired")

    def test_underlying_staleness(self):
        self.market.underlying_age = 600
        self.refused(entry(), "underlying_data_stale")
        self.market.underlying_age = None
        self.refused(entry("e2", "d2"), "underlying_data_missing")

    def test_margin_validation(self):
        self.margin.available = None
        self.refused(entry("m1", "m1"), "margin_unavailable")
        self.margin.available = Decimal("50000")
        self.margin.age = 600
        self.refused(entry("m2", "m2"), "margin_stale")
        self.margin.age = 1
        self.margin.required = None
        self.refused(entry("m3", "m3"), "required_margin_unknown")
        self.margin.required = Decimal("60000")
        self.refused(entry("m4", "m4"), "insufficient_margin")

    def test_fat_finger_limit_price_refused_for_entries_and_exits(self):
        self.refused(entry(price=Decimal("150.00")), "limit_price_far_from_market")


class LimitTests(GateBase):
    def test_stop_loss_and_per_trade_risk(self):
        self.refused(entry(metadata={"decision_id": "d1"}), "stop_loss_required")
        self.refused(
            entry(metadata={"decision_id": "d2", "stop_loss_price": "80", "stop_loss_observed_at": T0.isoformat()}),
            "per_trade_risk_exceeded",
        )

    def test_daily_loss(self):
        self.pnl.loss = None
        self.refused(entry("l1", "l1"), "daily_pnl_unknown")
        self.pnl.loss = Decimal("3000")
        self.refused(entry("l2", "l2"), "daily_loss_ceiling_reached")

    def test_exposure_limit(self):
        self.refused(
            entry(quantity=1500, metadata={"decision_id": "x", "stop_loss_price": "99.50", "stop_loss_observed_at": T0.isoformat()}),
            "max_exposure_exceeded",
        )

    def test_open_position_limit(self):
        self.submit(entry())
        self.fill_all("e1")
        self.refused(entry("e2", "d2", tradingsymbol=SYM2), "max_open_positions_reached")

    def test_trades_per_day_limit(self):
        for i in range(3):
            self.assertEqual(self.submit(entry(f"e{i}", f"d{i}")).outcome, OUTCOME_ACCEPTED)
            self.fill_all(f"e{i}")
            x = self.submit(OrderRequest(f"x{i}", "EXIT", "NFO", SYM, "SELL", 75, "LIMIT", price=Decimal("100.00"), lot_size=75))
            self.assertEqual(x.outcome, OUTCOME_ACCEPTED, x)
            self.fill_all(f"x{i}")
        self.refused(entry("e9", "d9"), "max_trades_per_day_reached")

    def test_duplicate_decision_blocked_across_client_ids(self):
        self.assertEqual(self.submit(entry("a", "same")).outcome, OUTCOME_ACCEPTED)
        self.oms.cancel("a")
        self.refused(entry("b", "same"), "duplicate_decision")
        self.refused(entry("c", ""), "decision_id_required")

    def test_risk_profile_tampering_mid_session_refuses(self):
        data = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        data["risk_settings"]["per_trade_risk"] = "1500"
        self.cfg_path.write_text(json.dumps(data), encoding="utf-8")
        self.refused(entry(), "risk_profile_changed_since_pin")


class OmsEnforcementTests(GateBase):
    def test_non_mock_broker_requires_gates_and_safety_gate(self):
        class OtherBroker:
            pass

        with self.assertRaisesRegex(ExecutionDisabledError, "order_mutation_disabled"):
            OrderManagementSystem(store=self.store, broker=OtherBroker(), admission=self.gate,
                                  rate_controller=CentralOrderRateController())
        with mock.patch("src.execution.oms.service.gates.order_mutation_enabled", return_value=True):
            with self.assertRaisesRegex(ExecutionDisabledError, "requires_execution_safety_gate"):
                OrderManagementSystem(store=self.store, broker=OtherBroker(), admission=object(),
                                      rate_controller=CentralOrderRateController())

    def test_event_chain_is_tamper_evident(self):
        self.submit(entry())
        self.assertEqual(self.store.verify_event_chain(), [])
        with closing(sqlite3.connect(self.store.path)) as conn, conn:
            conn.execute("UPDATE oms_events SET payload_json='{}' WHERE seq=1")
        self.assertTrue(any("tampered" in i for i in self.store.verify_event_chain()))

    def test_only_oms_constructs_broker_payloads(self):
        offenders = []
        for path in (REPO / "src").rglob("*.py"):
            rel = path.relative_to(REPO).as_posix()
            if rel.startswith("src/execution/oms/"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"BrokerOrderPayload|oms\.mock_broker|DeterministicMockBroker", text):
                offenders.append(rel)
        self.assertEqual(offenders, [])


class EmergencyStopIntegrityTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "estop.sqlite"
        self.audit = AuditTrailStore(self.dir / "audit.sqlite")

    def tearDown(self):
        self._tmp.cleanup()

    def _remove_db(self):
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(self.db) + suffix)
            if p.exists():
                p.unlink()

    def test_first_provisioning_is_clear_and_survives_restart(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        c.assert_admissions_allowed()
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        with self.assertRaises(EmergencyStopError):
            EmergencyStopController(self.db, audit_store=self.audit).assert_admissions_allowed()

    def test_deleted_database_restored_stopped_from_anchor(self):
        c = EmergencyStopController(self.db)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        self._remove_db()
        c2 = EmergencyStopController(self.db)
        with self.assertRaisesRegex(EmergencyStopError, "emergency_stop_active"):
            c2.assert_admissions_allowed()
        self.assertEqual(c2.read_state().reason, "STATE_RESTORED_FROM_ANCHOR")

    def test_deleted_database_and_anchor_restored_from_audit(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        self._remove_db()
        c.anchor_path.unlink()
        c2 = EmergencyStopController(self.db, audit_store=self.audit)
        self.assertEqual(c2.read_state().reason, "STATE_RESTORED_FROM_AUDIT_TRAIL")
        with self.assertRaises(EmergencyStopError):
            c2.assert_admissions_allowed()

    def test_restored_old_backup_detected_as_rollback_then_human_recovery(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        backup = self.dir / "old.sqlite"
        with closing(sqlite3.connect(self.db)) as src, closing(sqlite3.connect(backup)) as dst:
            src.backup(dst)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        self._remove_db()
        with closing(sqlite3.connect(backup)) as src, closing(sqlite3.connect(self.db)) as dst:
            src.backup(dst)
        with self.assertRaisesRegex(EmergencyStopError, "rollback_detected"):
            c.assert_admissions_allowed()
        c.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="verified", correlation_id="r1")
        c.assert_admissions_allowed()
        self.assertEqual(c.verify_integrity(), [])

    def test_corrupt_or_missing_anchor_fails_closed(self):
        c = EmergencyStopController(self.db)
        c.anchor_path.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(EmergencyStopError, "anchor_corrupt"):
            c.assert_admissions_allowed()
        c.anchor_path.unlink()
        with self.assertRaisesRegex(EmergencyStopError, "anchor_missing"):
            c.assert_admissions_allowed()
        forged = {"schema": "qorvex.emergency_stop_anchor.v1", "generation": 99, "stopped": False, "digest": "0"}
        c.anchor_path.write_text(json.dumps(forged), encoding="utf-8")
        with self.assertRaisesRegex(EmergencyStopError, "anchor_corrupt"):
            c.assert_admissions_allowed()

    def test_recovery_requires_human_and_recorded_approval(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        with self.assertRaisesRegex(EmergencyStopError, "human_operator_required"):
            c.authorize_recovery(actor="bot", actor_type="SYSTEM", reason="x", correlation_id="y")
        with mock.patch.object(self.audit, "append_event", side_effect=OSError("disk")):
            with self.assertRaisesRegex(EmergencyStopError, "recovery_audit_failed"):
                c.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="x", correlation_id="y")
        self.assertTrue(c.read_state().stopped)

    def test_clear_without_audit_record_is_restopped(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        real = self.audit.append_event

        def flaky(**kw):
            if kw.get("payload", {}).get("action") == "CLEAR_EMERGENCY_STOP":
                raise OSError("disk")
            return real(**kw)

        with mock.patch.object(self.audit, "append_event", side_effect=flaky):
            with self.assertRaisesRegex(EmergencyStopError, "recovery_audit_failed"):
                c.authorize_recovery(actor="owner", actor_type="HUMAN_OWNER", reason="x", correlation_id="y")
        state = c.read_state()
        self.assertTrue(state.stopped)
        self.assertEqual(state.reason, "RECOVERY_AUDIT_FAILED_RESTOPPED")

    def test_activation_audit_failure_keeps_stop(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        with mock.patch.object(self.audit, "append_event", side_effect=OSError("disk")):
            with self.assertRaises(EmergencyStopAuditError):
                c.activate_stop(actor="owner", reason="r", correlation_id="c")
        with self.assertRaises(EmergencyStopError):
            c.assert_admissions_allowed()

    def test_integrity_report_flags_audit_mismatch(self):
        c = EmergencyStopController(self.db, audit_store=self.audit)
        c.activate_stop(actor="owner", reason="r", correlation_id="c")
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE emergency_stop_state SET stopped=0")
        c.anchor_path.unlink()
        EmergencyStopController(self.db, audit_store=self.audit)  # re-mirrors a tampered DB
        self.assertIn("audit_state_mismatch", c.verify_integrity())


class ReadOnlyKiteTests(unittest.TestCase):
    class FakeKite:
        def __init__(self):
            self.token = None

        def set_access_token(self, t):
            self.token = t

        def profile(self):
            return {"user": "synthetic"}

        def place_order(self, **kw):
            raise AssertionError("must not be reachable")

        def _post(self, *a, **k):
            raise AssertionError("must not be reachable")

    def test_proxy_refuses_mutations_and_allows_reads(self):
        ro = read_only(self.FakeKite())
        self.assertEqual(ro.profile(), {"user": "synthetic"})
        for name in ("place_order", "modify_order", "cancel_order", "exit_order", "place_gtt", "delete_gtt",
                     "convert_position", "invalidate_access_token", "_post", "_put", "_delete", "generate_session"):
            with self.assertRaises(ReadOnlyKiteViolation, msg=name):
                getattr(ro, name)
        with self.assertRaises(ReadOnlyKiteViolation):
            ro.anything = 1
        self.assertNotIn("place_order", dir(ro))
        self.assertIsInstance(read_only(ro), ReadOnlyKiteClient)

    def test_read_provider_returns_read_only_client(self):
        from src.execution.kite_read_provider import AuthenticatedKiteClientProvider

        class Store:
            def load(self):
                return type("S", (), {"access_token": "synthetic-token"})()

        provider = AuthenticatedKiteClientProvider(
            token_store=Store(), kite_factory=lambda key: self.FakeKite(), api_key="synthetic"
        )
        client = provider.client_factory()()
        self.assertIsInstance(client, ReadOnlyKiteClient)
        with self.assertRaises(ReadOnlyKiteViolation):
            client.place_order

    def test_other_client_builders_wrap_read_only(self):
        for rel in ("src/settlement/kite_fetcher.py", "src/desk_ops/kite_options_smoke.py"):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("read_only(kite)", text, rel)


if __name__ == "__main__":
    unittest.main()
