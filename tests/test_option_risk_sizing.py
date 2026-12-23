"""Offline tests for underlying-led option sizing and fail-closed risk settings.

All contract, quote, bound and cost values are SYNTHETIC test fixtures, labelled as
such. They are not real NIFTY contract specifications, approved risk ranges or charges.
"""

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from src.operational_risk import option_sizing as os_
from src.risk.config import TradeCosts

NOW = datetime(2030, 1, 4, 10, 0, tzinfo=timezone.utc)

# SYNTHETIC_TEST values only.
CONTRACT = os_.ContractMetadata(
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
QUOTE = os_.OptionQuote(
    symbol=CONTRACT.symbol,
    bid=Decimal("100.00"),
    ask=Decimal("101.00"),
    quote_time=NOW - timedelta(seconds=2),
    volume=5000,
    open_interest=20000,
)
COSTS = TradeCosts(transaction_costs=Decimal("10.00"), slippage=Decimal("5.00"))

SETTINGS = os_.RiskSettings(
    per_trade_risk=Decimal("1000.00"),
    daily_loss_ceiling=Decimal("3000.00"),
    max_trades_per_day=3,
    max_open_positions=1,
    max_exposure=Decimal("100000.00"),
    max_spread_pct=Decimal("2.00"),
    min_volume=100,
    max_quote_age_seconds=10,
    max_metadata_age_days=7,
)
BOUNDS = os_.RiskSettingBounds(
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


def _size(**overrides):
    kwargs = dict(
        candidate_id="cand-1",
        contract=CONTRACT,
        quote=QUOTE,
        entry_premium=Decimal("100.50"),
        stop_premium=Decimal("95.00"),
        settings=SETTINGS,
        bounds=BOUNDS,
        cost_per_lot=COSTS,
        now=NOW,
        trades_today=0,
        open_positions=0,
        daily_realized_loss=Decimal("0"),
        open_exposure=Decimal("0"),
    )
    kwargs.update(overrides)
    return os_.size_option_trade(**kwargs)


class ApprovedRangeTests(unittest.TestCase):
    def test_unapproved_bound_blocks_everything(self):
        bounds = os_.RiskSettingBounds(**{**BOUNDS.__dict__, "per_trade_risk": None})
        d = _size(bounds=bounds)
        self.assertFalse(d.approved)
        self.assertEqual(d.reason_code, os_.RISK_RANGE_NOT_APPROVED)

    def test_setting_outside_range_is_rejected(self):
        d = _size(settings=os_.RiskSettings(**{**SETTINGS.__dict__, "per_trade_risk": Decimal("9999")}))
        self.assertEqual(d.reason_code, os_.RISK_SETTING_OUT_OF_RANGE)

    def test_change_with_audit_record_is_accepted_within_range(self):
        new, rec, detail = os_.apply_setting_change(
            SETTINGS, BOUNDS, "per_trade_risk", Decimal("750"),
            changed_at=NOW, reason="owner adjustment",
        )
        self.assertIsNotNone(new)
        self.assertEqual(new.per_trade_risk, Decimal("750"))
        self.assertEqual(rec.old_value, Decimal("1000.00"))
        self.assertEqual(rec.reason, "owner adjustment")

    def test_change_without_reason_is_rejected(self):
        new, rec, detail = os_.apply_setting_change(
            SETTINGS, BOUNDS, "per_trade_risk", Decimal("750"), changed_at=NOW, reason="  "
        )
        self.assertIsNone(new)
        self.assertIsNone(rec)

    def test_change_out_of_range_is_rejected(self):
        new, _, _ = os_.apply_setting_change(
            SETTINGS, BOUNDS, "per_trade_risk", Decimal("1"), changed_at=NOW, reason="x"
        )
        self.assertIsNone(new)


class ContractMetadataTests(unittest.TestCase):
    def test_missing_metadata_rejected(self):
        self.assertEqual(_size(contract=None).reason_code, os_.CONTRACT_METADATA_MISSING)

    def test_stale_metadata_rejected(self):
        old = os_.ContractMetadata(**{**CONTRACT.__dict__, "as_of": NOW - timedelta(days=8)})
        self.assertEqual(_size(contract=old).reason_code, os_.CONTRACT_METADATA_STALE)

    def test_expired_contract_rejected(self):
        exp = os_.ContractMetadata(**{**CONTRACT.__dict__, "expiry": date(2030, 1, 1)})
        self.assertEqual(_size(contract=exp).reason_code, os_.CONTRACT_EXPIRED)

    def test_zero_lot_size_is_inconsistent(self):
        bad = os_.ContractMetadata(**{**CONTRACT.__dict__, "lot_size": 0})
        self.assertEqual(_size(contract=bad).reason_code, os_.CONTRACT_METADATA_INCONSISTENT)

    def test_wrong_option_type_is_inconsistent(self):
        bad = os_.ContractMetadata(**{**CONTRACT.__dict__, "option_type": "FUT"})
        self.assertEqual(_size(contract=bad).reason_code, os_.CONTRACT_METADATA_INCONSISTENT)

    def test_metadata_as_of_in_future_is_inconsistent(self):
        bad = os_.ContractMetadata(**{**CONTRACT.__dict__, "as_of": NOW + timedelta(hours=1)})
        self.assertEqual(_size(contract=bad).reason_code, os_.CONTRACT_METADATA_INCONSISTENT)


class QuoteTests(unittest.TestCase):
    def test_stale_quote_rejected(self):
        q = os_.OptionQuote(**{**QUOTE.__dict__, "quote_time": NOW - timedelta(seconds=60)})
        self.assertEqual(_size(quote=q).reason_code, os_.QUOTE_STALE)

    def test_inverted_quote_rejected(self):
        q = os_.OptionQuote(**{**QUOTE.__dict__, "bid": Decimal("102"), "ask": Decimal("101")})
        self.assertEqual(_size(quote=q).reason_code, os_.QUOTE_INVALID)

    def test_wide_spread_rejected(self):
        q = os_.OptionQuote(**{**QUOTE.__dict__, "bid": Decimal("90"), "ask": Decimal("110")})
        self.assertEqual(_size(quote=q).reason_code, os_.SPREAD_TOO_WIDE)

    def test_low_volume_rejected(self):
        q = os_.OptionQuote(**{**QUOTE.__dict__, "volume": 5})
        self.assertEqual(_size(quote=q).reason_code, os_.LIQUIDITY_INSUFFICIENT)

    def test_quote_symbol_mismatch_rejected(self):
        q = os_.OptionQuote(**{**QUOTE.__dict__, "symbol": "OTHER"})
        self.assertEqual(_size(quote=q).reason_code, os_.QUOTE_INVALID)


class SizingTests(unittest.TestCase):
    def test_quantity_is_whole_lots_and_within_risk(self):
        d = _size()
        self.assertTrue(d.approved, d.reason_detail)
        # per lot: (100.50-95.00)*10*1 = 55.00 gross + 15.00 costs = 70.00
        self.assertEqual(d.per_lot_worst_loss, Decimal("70.00"))
        # floor(1000 / 70) = 14 lots
        self.assertEqual(d.lots, 14)
        self.assertEqual(d.quantity, 140)
        self.assertEqual(d.quantity % CONTRACT.lot_size, 0)
        self.assertLessEqual(d.worst_case_total_loss, SETTINGS.per_trade_risk)

    def test_one_lot_exceeding_risk_is_rejected(self):
        # Approved floor is 100; one lot costs 55 gross + 200 slippage = 255 > 100.
        tight = os_.RiskSettings(**{**SETTINGS.__dict__, "per_trade_risk": Decimal("100")})
        d = _size(settings=tight, cost_per_lot=TradeCosts(Decimal("10"), Decimal("200")))
        self.assertEqual(d.reason_code, os_.MIN_LOT_EXCEEDS_RISK)

    def test_invalid_stop_rejected(self):
        d = _size(stop_premium=Decimal("101"))
        self.assertEqual(d.reason_code, os_.STOP_INVALID)

    def test_entry_outside_quote_rejected(self):
        d = _size(entry_premium=Decimal("150"))
        self.assertEqual(d.reason_code, os_.QUOTE_INVALID)

    def test_missing_costs_rejected(self):
        self.assertEqual(_size(cost_per_lot=None).reason_code, os_.INVALID_INPUT)

    def test_daily_trade_limit(self):
        self.assertEqual(_size(trades_today=3).reason_code, os_.MAX_DAILY_TRADES_REACHED)

    def test_open_position_limit(self):
        self.assertEqual(_size(open_positions=1).reason_code, os_.MAX_OPEN_POSITIONS_REACHED)

    def test_daily_loss_ceiling_includes_this_trade(self):
        d = _size(daily_realized_loss=Decimal("2950"))
        self.assertEqual(d.reason_code, os_.DAILY_LOSS_LIMIT_EXCEEDED)

    def test_exposure_limit(self):
        d = _size(open_exposure=Decimal("99900"))
        self.assertEqual(d.reason_code, os_.EXPOSURE_LIMIT_EXCEEDED)

    def test_decision_is_traceable(self):
        d = _size(candidate_id="trace-42")
        self.assertEqual(d.candidate_id, "trace-42")
        self.assertIn("metadata_as_of", d.trace)
        self.assertIn("quote_time", d.trace)


if __name__ == "__main__":
    unittest.main()
