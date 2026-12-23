"""Focused offline checks for owner-approved PAPER_LIVE_DATA desk_config.

Does not connect to Kite/PostgreSQL, start the collector, or place orders.
"""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from src.desk_ops.owner_inputs import load_active_risk_profile, load_desk_config_json
from src.desk_ops.risk_profile import (
    build_admission_risk_snapshot,
    fingerprint_profile,
    parse_risk_bounds,
    parse_risk_settings,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.read_only_readiness import assess_read_only_readiness
from src.execution.validation_sources import (
    RESULT_BLOCKED,
    RESULT_NOT_TESTED,
    RESULT_PASS,
    SOURCE_MOCK,
)
from src.operational_risk import option_sizing as os_
from src.operational_risk.option_sizing import validate_settings
from src.risk.config import TradeCosts

REPO = Path(__file__).resolve().parents[1]
DESK_CONFIG = REPO / "config" / "operator" / "desk_config.json"
NOW = datetime(2030, 1, 4, 10, 0, tzinfo=timezone.utc)

EXPECTED_BOUNDS = {
    "per_trade_risk": ["100", "5000"],
    "daily_loss_ceiling": ["100", "10000"],
    "max_trades_per_day": [1, 10],
    "max_open_positions": [1, 3],
    "max_exposure": ["10000", "500000"],
    "max_spread_pct": ["0.5", "5"],
    "min_volume": [1, 1000],
    "max_quote_age_seconds": [1, 30],
    "max_metadata_age_days": [1, 30],
}


class OwnerApprovedPaperLiveRiskConfigTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(DESK_CONFIG.read_text(encoding="utf-8"))
        self.profile = load_active_risk_profile(DESK_CONFIG)

    def test_01_owner_approval_active(self):
        self.assertIs(self.payload.get("owner_approved"), True)
        self.assertNotIn("_documentation", self.payload)
        self.assertNotIn("TEMPLATE ONLY", DESK_CONFIG.read_text(encoding="utf-8").upper())
        self.assertTrue(self.profile["complete"])
        self.assertTrue(self.profile["active"])
        self.assertTrue(self.profile.get("risk_profile_id"))
        self.assertTrue(self.profile.get("fingerprint"))

    def test_02_confirmed_values(self):
        settings = self.payload["risk_settings"]
        self.assertEqual(settings["per_trade_risk"], "100")
        self.assertEqual(settings["daily_loss_ceiling"], "400")
        self.assertEqual(settings["max_trades_per_day"], 3)
        self.assertEqual(settings["max_open_positions"], 1)
        self.assertEqual(settings["max_exposure"], "10000")
        self.assertEqual(settings["max_spread_pct"], "2")
        self.assertEqual(settings["min_volume"], 100)
        self.assertEqual(settings["max_quote_age_seconds"], 10)
        self.assertEqual(settings["max_metadata_age_days"], 7)
        self.assertEqual(self.payload["stop_freshness_seconds"], 300)
        self.assertEqual(self.payload["max_underlying_age_seconds"], 120)
        self.assertEqual(self.payload["max_quote_age_seconds"], 10)
        self.assertEqual(self.payload["max_collector_evidence_age_seconds"], 120)
        self.assertEqual(self.payload["cost_per_lot"]["transaction_costs"], "10")
        self.assertEqual(self.payload["cost_per_lot"]["slippage"], "5")
        self.assertNotIn("capital_basis", self.payload)
        self.assertNotIn("capital_basis", settings)

    def test_03_all_bounds_reviewed_and_in_range(self):
        raw_bounds = self.payload["risk_bounds"]
        self.assertEqual(set(raw_bounds), set(EXPECTED_BOUNDS))
        for name, expected in EXPECTED_BOUNDS.items():
            actual = [str(raw_bounds[name][0]), str(raw_bounds[name][1])]
            self.assertEqual(actual, [str(expected[0]), str(expected[1])], name)
        parsed = parse_risk_settings(self.payload["risk_settings"])
        bounds = parse_risk_bounds(self.payload["risk_bounds"])
        ok, code, detail = validate_settings(parsed, bounds)
        self.assertTrue(ok, f"{code}:{detail}")

    def test_04_config_editable_without_source_changes(self):
        self.assertIn("risk_bounds", self.payload)
        config = load_desk_config_json(DESK_CONFIG)
        self.assertEqual(config.environment, "PAPER_LIVE_DATA")
        self.assertTrue(config.is_complete())

    def test_05_session_snapshot_immutable_after_config_change(self):
        settings = parse_risk_settings(self.payload["risk_settings"])
        bounds = parse_risk_bounds(self.payload["risk_bounds"])
        costs = TradeCosts(Decimal("10"), Decimal("5"))
        decision = os_.SizingDecision(
            approved=True,
            reason_code="APPROVED",
            reason_detail="test",
            candidate_id="c1",
            lots=1,
            quantity=10,
            per_lot_worst_loss=Decimal("80"),
            worst_case_total_loss=Decimal("80"),
            exposure=Decimal("5000"),
        )
        snap = build_admission_risk_snapshot(
            settings=settings,
            bounds=bounds,
            cost_per_lot=costs,
            decision=decision,
            risk_profile_id=self.payload["risk_profile_id"],
            risk_profile_approved_at=self.payload["risk_profile_approved_at"],
        )
        frozen = dict(snap)
        mutated = parse_risk_settings(
            {**self.payload["risk_settings"], "per_trade_risk": "200"}
        )
        self.assertEqual(snap["risk_settings"]["per_trade_risk"], "100")
        self.assertEqual(mutated.per_trade_risk, Decimal("200"))
        self.assertEqual(snap, frozen)
        self.assertEqual(self.profile["fingerprint"], fingerprint_profile(self.profile))

    def test_06_max_exposure_enforced_by_option_sizing(self):
        settings = parse_risk_settings(self.payload["risk_settings"])
        bounds = parse_risk_bounds(self.payload["risk_bounds"])
        contract = os_.ContractMetadata(
            symbol="SYNTH_NIFTY_CE_TEST",
            underlying="NIFTY",
            option_type="CE",
            expiry=date(2030, 1, 31),
            strike=Decimal("22000"),
            lot_size=10,
            multiplier=Decimal("1"),
            tick_size=Decimal("0.05"),
            as_of=NOW - timedelta(days=1),
        )
        quote = os_.OptionQuote(
            symbol=contract.symbol,
            bid=Decimal("100.00"),
            ask=Decimal("101.00"),
            quote_time=NOW - timedelta(seconds=2),
            volume=5000,
            open_interest=20000,
        )
        decision = os_.size_option_trade(
            candidate_id="exp1",
            contract=contract,
            quote=quote,
            entry_premium=Decimal("100.50"),
            stop_premium=Decimal("95.00"),
            settings=settings,
            bounds=bounds,
            cost_per_lot=TradeCosts(Decimal("10"), Decimal("5")),
            now=NOW,
            trades_today=0,
            open_positions=0,
            daily_realized_loss=Decimal("0"),
            open_exposure=Decimal("10000"),
        )
        self.assertFalse(decision.approved)
        self.assertEqual(decision.reason_code, os_.EXPOSURE_LIMIT_EXCEEDED)

    def test_07_execution_gates_unchanged(self):
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_08_offline_readiness_owner_profile_pass(self):
        report = assess_read_only_readiness(
            data_source=SOURCE_MOCK,
            desk_config_path=DESK_CONFIG,
            test_feed_health=False,
            test_collector=False,
            test_broker_read=False,
            test_kite_auth=False,
            test_nifty_ops_dsn=False,
            test_collector_status_log_path=False,
        )
        by_name = {c.name: c for c in report.checks}
        self.assertEqual(by_name["owner_risk_profile"].result, RESULT_PASS)
        self.assertEqual(by_name["order_mutation_gate"].result, RESULT_PASS)
        self.assertEqual(
            by_name["risk_session_confirmation"].result, RESULT_NOT_TESTED
        )
        # Without live integrations this offline assessment is NOT_TESTED overall
        # unless another BLOCKED check is present; confirmation is not supplied.
        self.assertNotEqual(report.overall, RESULT_PASS)


if __name__ == "__main__":
    unittest.main()
