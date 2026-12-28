"""QORVEX M6: stop freshness, broker-account provenance, market evidence, and readiness.

Synthetic data and mocked broker responses only. No network, no live orders, no .kite access.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED  # noqa: E402
from src.execution import execution_safety as es  # noqa: E402
from src.execution.broker_account import (  # noqa: E402
    SOURCE_KITE_READ_ONLY,
    SOURCE_MOCK_OFFLINE,
    DisabledOrderExecutionProvider,
    KiteReadOnlyAccountProvider,
    MockOfflineAccountProvider,
    PaperSimulationAccountProvider,
)
from src.execution.execution_readiness import NOT_READY, assess_execution_readiness, default_offline_readiness  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.oms.service import OUTCOME_ACCEPTED  # noqa: E402
from src.execution.transient_market_evidence import SOURCE_TRANSIENT_KITE_MEMORY, TransientMemoryMarketData  # noqa: E402
from src.operations.read_only_kite import ReadOnlyKiteClient  # noqa: E402
from tests.test_m4_3_risk_safety import (  # noqa: E402
    KEY,
    SYM,
    T0,
    GateBase,
    attest,
    entry,
    write_desk_config,
)

REPO = Path(__file__).resolve().parents[1]
APPROVED_HASH = "7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16"


class FakeKite:
    def __init__(self) -> None:
        self.fail = False

    def profile(self):
        if self.fail:
            raise ConnectionError("synthetic")
        return {"user_id": "SYNTHETIC1"}

    def margins(self):
        return {"equity": {"available": {"live_balance": "25000", "cash": "25000"}, "utilised": {"debits": "100"}}}

    def positions(self):
        return {"net": [{"tradingsymbol": SYM, "exchange": "NFO", "quantity": 0, "realised": "0", "unrealised": "0"}], "day": []}

    def orders(self):
        return [{"order_id": "1", "tradingsymbol": SYM, "status": "COMPLETE", "quantity": 75}]

    def place_order(self, **kw):
        raise AssertionError("must not place")

    def modify_order(self, **kw):
        raise AssertionError("must not modify")

    def cancel_order(self, **kw):
        raise AssertionError("must not cancel")


class StopFreshnessTests(GateBase):
    def _submit_stop(self, observed, cid="s1"):
        self.clock.advance(1)
        req = entry(cid, cid, metadata={
            "decision_id": cid,
            "stop_loss_price": "90",
            "stop_loss_observed_at": observed,
        })
        return self.oms.submit(req)

    def test_fresh_stop_admitted(self):
        res = self._submit_stop(T0.isoformat())
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)

    def test_missing_stop_timestamp_refused_and_audited(self):
        self.refused(entry(metadata={"decision_id": "d1", "stop_loss_price": "90"}), "stop_timestamp_missing")
        reasons = [e.payload["reason"] for e in self.audit.list_events(event_type="COMPLIANCE_DECISION")]
        self.assertIn("stop_timestamp_missing", reasons)

    def test_malformed_and_naive_and_future_timestamps(self):
        self.refused(entry("m1", "m1", metadata={"decision_id": "m1", "stop_loss_price": "90",
                                                 "stop_loss_observed_at": "not-a-timestamp"}), "stop_timestamp_malformed")
        self.refused(entry("m2", "m2", metadata={"decision_id": "m2", "stop_loss_price": "90",
                                                 "stop_loss_observed_at": "2026-01-05T04:00:00"}), "stop_timestamp_naive")
        future = (T0 + timedelta(seconds=20)).isoformat()
        self.refused(entry("m3", "m3", metadata={"decision_id": "m3", "stop_loss_price": "90",
                                                 "stop_loss_observed_at": future}), "stop_timestamp_in_future")

    def test_boundary_uses_profile_threshold(self):
        profile = self.profile.verify()
        self.assertEqual(profile.stop_freshness_seconds, 300)
        now = T0 + timedelta(seconds=1)
        exact = (now - timedelta(seconds=300)).isoformat()
        res = self._submit_stop(exact, "b1")
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)
        self.oms.cancel("b1")
        stale = (T0 + timedelta(seconds=2) - timedelta(seconds=301)).isoformat()
        self.clock.t = T0 + timedelta(seconds=1)
        refused = self._submit_stop(stale, "b2")
        self.assertEqual(refused.outcome, "REFUSED")
        self.assertIn("stop_evidence_stale", refused.reason)

    def test_threshold_comes_from_pinned_profile_not_a_constant(self):
        write_desk_config(self.cfg_path, stop_freshness_seconds=30)
        self.profile = es.PinnedRiskProfile(self.cfg_path, attestation=attest(self.cfg_path), attestation_key=KEY)
        self.gate = self._gate()
        self.oms._admission = self.gate
        now = T0 + timedelta(seconds=1)
        stale = (now - timedelta(seconds=31)).isoformat()
        refused = self._submit_stop(stale, "p1")
        self.assertIn("stop_evidence_stale", refused.reason)
        self.clock.t = T0
        fresh = self._submit_stop((T0 + timedelta(seconds=1) - timedelta(seconds=10)).isoformat(), "p2")
        self.assertEqual(fresh.outcome, OUTCOME_ACCEPTED, fresh)

    def test_future_within_skew_is_accepted(self):
        now = T0 + timedelta(seconds=1)
        skewed = (now + timedelta(seconds=5)).isoformat()
        res = self._submit_stop(skewed, "f1")
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED, res)


class MarketEvidenceTests(GateBase):
    def test_invalid_underlying_and_collector_evidence(self):
        self.market.underlying_px = Decimal("0")
        self.refused(entry("u1", "u1"), "underlying_price_invalid")
        self.market.underlying_px = Decimal("24000")
        self.market.collector_age = 500
        self.refused(entry("u2", "u2"), "collector_evidence_stale")
        self.market.collector_age = None
        self.refused(entry("u3", "u3"), "collector_evidence_missing")

    def test_naive_quote_and_missing_provenance(self):
        naive = es.QuoteSnapshot(Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000,
                                 datetime(2026, 1, 5, 4, 0), "MOCK_OFFLINE")
        self.market.quotes[SYM] = naive
        self.refused(entry("n1", "n1"), "quote_timestamp_naive")
        self.market.quotes[SYM] = es.QuoteSnapshot(
            Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, T0
        )
        self.refused(entry("n2", "n2"), "quote_provenance_missing")
        self.market.quotes[SYM] = es.QuoteSnapshot(
            Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, T0, "UNTRUSTED"
        )
        self.refused(entry("n3", "n3"), "quote_provenance_rejected")

    def test_spread_boundary_uses_profile(self):
        # max_spread_pct is 2. Exactly 2% is accepted; wider is refused.
        self.market.quotes[SYM] = es.QuoteSnapshot(
            Decimal("99"), Decimal("101"), Decimal("100"), 1000, T0, "MOCK_OFFLINE"
        )
        self.assertEqual(self.submit(entry("sp1", "sp1")).outcome, OUTCOME_ACCEPTED)
        self.oms.cancel("sp1")
        self.market.quotes[SYM] = es.QuoteSnapshot(
            Decimal("98.90"), Decimal("101.10"), Decimal("100"), 1000, T0, "MOCK_OFFLINE"
        )
        self.refused(entry("sp2", "sp2"), "spread_too_wide")

    def test_transient_memory_port_never_persists(self):
        port = TransientMemoryMarketData()
        spec = self.market.instrument("NFO", SYM)
        quote = es.QuoteSnapshot(Decimal("99.95"), Decimal("100.05"), Decimal("100"), 1000, T0, SOURCE_TRANSIENT_KITE_MEMORY)
        port.observe(spec, quote, underlying_price=Decimal("24000"), underlying_at=T0, collector_at=T0)
        self.assertEqual(port.provenance()["persistence"], "memory_only")
        self.assertFalse(port.provenance()["kite_live_persisted"])
        self.assertEqual(port.quote("NFO", SYM).source, SOURCE_TRANSIENT_KITE_MEMORY)


class BrokerAccountTests(GateBase):
    def test_unavailable_stale_positions_and_orders_fail_closed(self):
        self.account.unavailable = True
        self.refused(entry("a1", "a1"), "broker_account_unavailable")
        self.account.unavailable = False
        self.account.age_seconds = 120
        self.refused(entry("a2", "a2"), "broker_account_stale")
        self.account.age_seconds = 1
        self.account.positions_verified = False
        self.refused(entry("a3", "a3"), "broker_positions_unverified")
        self.account.positions_verified = True
        self.account.orders_reconciled = False
        self.refused(entry("a4", "a4"), "broker_orders_unreconciled")

    def test_missing_identity_and_funds(self):
        self.account.account_id = ""
        self.refused(entry("i1", "i1"), "broker_identity_unverified")
        self.account.account_id = "MOCK-OFFLINE-ACCOUNT"
        self.account.available_funds = None
        self.refused(entry("i2", "i2"), "broker_funds_unavailable")

    def test_mock_cannot_satisfy_genuine_requirement(self):
        self.gate = self._gate(require_genuine_account=True)
        self.oms._admission = self.gate
        self.refused(entry("g1", "g1"), "broker_account_not_genuine")

    def test_emergency_stop_still_blocks(self):
        self.estop.activate_stop(actor="owner", reason="drill", correlation_id="m6")
        self.refused(entry("e1", "e1"), "emergency_stop_active")

    def test_unrealised_loss_counts_toward_daily_ceiling(self):
        self.account.unrealised_pnl = Decimal("-4000")
        self.refused(entry("l1", "l1"), "daily_loss_ceiling_reached")


class ProviderSeparationTests(unittest.TestCase):
    def test_mock_and_paper_are_not_genuine(self):
        clock = lambda: T0
        mock = MockOfflineAccountProvider(clock).snapshot(T0)
        paper = PaperSimulationAccountProvider(clock, buying_power=Decimal("10000")).snapshot(T0)
        self.assertEqual(mock.source, SOURCE_MOCK_OFFLINE)
        self.assertFalse(mock.genuine)
        self.assertEqual(paper.source, "PAPER_SIMULATION")
        self.assertFalse(paper.genuine)
        self.assertNotEqual(mock.source, SOURCE_KITE_READ_ONLY)

    def test_kite_read_only_provider_reads_and_refuses_mutation(self):
        provider = KiteReadOnlyAccountProvider(FakeKite())
        self.assertIsInstance(provider._client, ReadOnlyKiteClient)
        snap = provider.snapshot(T0)
        self.assertEqual(snap.source, SOURCE_KITE_READ_ONLY)
        self.assertTrue(snap.genuine)
        self.assertEqual(snap.account_id, "SYNTHETIC1")
        self.assertEqual(snap.available_funds, Decimal("25000"))
        self.assertEqual(snap.used_margin, Decimal("100"))
        self.assertEqual(snap.observed_at.tzinfo is not None, True)
        with self.assertRaises(Exception):
            provider._client.place_order
        disabled = DisabledOrderExecutionProvider()
        with self.assertRaisesRegex(Exception, "order_execution_disabled"):
            disabled.place_order({})

    def test_kite_failure_fails_closed(self):
        kite = FakeKite()
        kite.fail = True
        with self.assertRaisesRegex(Exception, "broker_account_unavailable"):
            KiteReadOnlyAccountProvider(kite).snapshot(T0)


class ReadinessTests(unittest.TestCase):
    def test_default_readiness_is_not_ready_and_observation_remains(self):
        report = default_offline_readiness(T0)
        self.assertEqual(report.overall, NOT_READY)
        self.assertFalse(report.execution_ready)
        self.assertTrue(report.observational_analysis_available)
        names = [p.name for p in report.pillars]
        self.assertEqual(
            names,
            ["market_data", "account_data", "risk_profile", "broker_authentication",
             "order_execution", "emergency_stop", "compliance"],
        )
        self.assertEqual(report.ui_status["execution_readiness"], NOT_READY)
        self.assertEqual(report.ui_status["observational_analysis"], "AVAILABLE")

    def test_mock_account_cannot_make_account_pillar_ready(self):
        snap = MockOfflineAccountProvider(lambda: T0).snapshot(T0)
        report = assess_execution_readiness(
            now=T0, market_data_ok=True, account=snap, risk_profile_ok=True,
            broker_authenticated=True, emergency_stop_clear=True, compliance_ok=True,
            quote_fresh=True, stop_fresh=True, funds_available=True, positions_reconciled=True,
        )
        self.assertEqual(report.overall, NOT_READY)
        account = next(p for p in report.pillars if p.name == "account_data")
        self.assertEqual(account.reason, "broker_account_not_genuine")
        execution = next(p for p in report.pillars if p.name == "order_execution")
        self.assertNotEqual(execution.status, "READY")

    def test_safety_switches_remain_false(self):
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(broker_cancel_all_enabled(), False)

    def test_approved_risk_profile_hash_and_thresholds_unchanged(self):
        path = REPO / "config" / "operator" / "desk_config.json"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(digest, APPROVED_HASH)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["stop_freshness_seconds"], 300)
        self.assertEqual(data["max_quote_age_seconds"], 10)
        self.assertEqual(data["max_underlying_age_seconds"], 120)
        self.assertEqual(data["max_collector_evidence_age_seconds"], 120)
        self.assertEqual(data["risk_settings"]["max_spread_pct"], "2")

    def test_ui_status_helper_lists_required_fields(self):
        from src.qorvex_ui.screens import _execution_readiness_rows

        class Snap:
            broker_connection_status = "DISABLED (Read-only / PAPER)"
            candle_freshness_status = "STALE"

        labels = [row[0] for row in _execution_readiness_rows(Snap())]
        for needed in ("Readiness Source", "A Market Data", "B Account Data", "C Risk Profile",
                       "D Broker Auth", "E Order Exec", "F Emergency Stop", "G Compliance",
                       "Exec Ready", "Observe"):
            self.assertIn(needed, labels)
        self.assertTrue(any(row[0] == "Exec Ready" and row[1] == "NOT_READY" for row in _execution_readiness_rows(Snap())))


if __name__ == "__main__":
    unittest.main()
