"""Offline end-to-end tests: options engine → candidate trace → manual stop → sizing →
risk admission → options paper service → exit → journal → report.

SYNTHETIC_TEST only. Risk settings, bounds, costs, stops, freshness bound and option
metadata are test fixtures. They are NOT owner-approved limits or real charges.
No database, Kite, collector, or order placement is involved.
"""

import unittest
from datetime import time as datetime_time, timedelta
from decimal import Decimal

from src.operational_risk import option_sizing as sz
from src.options_engine import engine as eng
from src.options_engine import pipeline as pl
from src.options_paper.service import ManualStop, OptionsPaperService
from src.risk.config import TradeCosts
from tests.test_options_engine import BEAR, BULL, FLAT, NOW, SPOT, _bars, _contract, _quote

# SYNTHETIC_TEST_CONFIG_NOT_OPERATIONAL
TEST_SETTINGS = sz.RiskSettings(
    per_trade_risk=Decimal("1000"), daily_loss_ceiling=Decimal("3000"), max_trades_per_day=3,
    max_open_positions=1, max_exposure=Decimal("100000"), max_spread_pct=Decimal("2"),
    min_volume=100, max_quote_age_seconds=10, max_metadata_age_days=7,
)
TEST_BOUNDS = sz.RiskSettingBounds(
    per_trade_risk=(Decimal("100"), Decimal("5000")), daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
    max_trades_per_day=(1, 10), max_open_positions=(1, 3), max_exposure=(Decimal("10000"), Decimal("500000")),
    max_spread_pct=(Decimal("0.5"), Decimal("5")), min_volume=(1, 1000),
    max_quote_age_seconds=(1, 30), max_metadata_age_days=(1, 30),
)
TEST_COSTS = TradeCosts(Decimal("10"), Decimal("5"))  # SYNTHETIC_TEST per-lot costs
TEST_MAX_STOP_AGE = 300  # SYNTHETIC_TEST freshness bound (seconds)
DEFAULT_CE = _contract(22100, "CE")


def _stop(symbol=DEFAULT_CE.symbol, price="45", set_at=NOW, source="SYNTHETIC_TEST"):
    return ManualStop(Decimal(price) if price is not None else None, source, set_at, symbol)


def _run(ledger, *, closes=BULL, chain=None, stop=None, settings=TEST_SETTINGS,
         bounds=TEST_BOUNDS, costs=TEST_COSTS, sentiment=None, now=NOW, max_stop_age=TEST_MAX_STOP_AGE):
    if chain is None:
        chain = [eng.ChainRow(DEFAULT_CE, _quote(DEFAULT_CE, "50.00", "50.10"))]
    if stop is None:
        stop = _stop(chain[0].contract.symbol if chain and chain[0].contract else DEFAULT_CE.symbol)
    return pl.run_workflow(
        bars=_bars(closes), chain=chain, spot=SPOT, now=now, ledger=ledger, stop=stop, target=None,
        max_stop_age_seconds=max_stop_age, settings=settings, bounds=bounds, cost_per_lot=costs,
        sentiment_regime=sentiment,
    )


def _ledger():
    return OptionsPaperService()


class DirectionalWorkflowTests(unittest.TestCase):
    def test_bullish_nifty_admits_ce_candidate(self):
        led = _ledger()
        t = _run(led)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(t.bias, "BULLISH")
        self.assertTrue(t.selected_symbol.startswith("SYNTH_CE"))
        self.assertEqual(led.open.option_type, "CE")
        self.assertEqual(t.paper_trade_id, led.open.trade_id)

    def test_bearish_nifty_admits_pe_candidate(self):
        led = _ledger()
        pe = _contract(22100, "PE")
        t = _run(led, closes=BEAR, chain=[eng.ChainRow(pe, _quote(pe, "50.00", "50.10"))])
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(led.open.option_type, "PE")

    def test_sideways_market_produces_no_directional_trade(self):
        led = _ledger()
        t = _run(led, closes=FLAT)
        self.assertEqual(t.status, pl.STATUS_NO_DIRECTIONAL)
        self.assertIsNone(led.open)
        self.assertEqual(led.trade_count, 0)

    def test_conflicting_sentiment_yields_no_position(self):
        led = _ledger()
        t = _run(led, sentiment="BEARISH")
        self.assertEqual(t.bias, "CONFLICTING")
        self.assertNotEqual(t.status, pl.STATUS_ADMITTED)
        self.assertIsNone(led.open)


class BlockedAndRejectedTests(unittest.TestCase):
    def _assert_no_position(self, led):
        self.assertIsNone(led.open)
        self.assertEqual(led.trade_count, 0)

    def test_missing_risk_approval_is_blocked(self):
        led = _ledger()
        t = _run(led, settings=None, bounds=None)
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, sz.RISK_RANGE_NOT_APPROVED)
        self._assert_no_position(led)

    def test_unapproved_bound_is_blocked_by_sizing(self):
        led = _ledger()
        bounds = sz.RiskSettingBounds(**{**TEST_BOUNDS.__dict__, "per_trade_risk": None})
        self.assertEqual(_run(led, bounds=bounds).status, pl.STATUS_BLOCKED)
        self._assert_no_position(led)

    def test_missing_stop_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=ManualStop(None, None, None, None))
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, pl.STOP_MISSING)
        self._assert_no_position(led)

    def test_stop_without_source_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=_stop(source=None))
        self.assertEqual(t.reason_code, pl.STOP_SOURCE_MISSING)
        self._assert_no_position(led)

    def test_stop_without_timestamp_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=_stop(set_at=None))
        self.assertEqual(t.reason_code, "STOP_TIMESTAMP_MISSING")
        self._assert_no_position(led)

    def test_stale_stop_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=_stop(set_at=NOW - timedelta(seconds=1000)))
        self.assertEqual(t.reason_code, "STOP_STALE")
        self._assert_no_position(led)

    def test_stop_for_another_contract_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=_stop(symbol="SYNTH_CE_OTHER"))
        self.assertEqual(t.reason_code, "STOP_CONTRACT_MISMATCH")
        self._assert_no_position(led)

    def test_stop_at_or_above_entry_is_blocked(self):
        led = _ledger()
        t = _run(led, stop=_stop(price="60"))
        self.assertEqual(t.reason_code, sz.STOP_INVALID)
        self._assert_no_position(led)

    def test_one_lot_exceeding_budget_is_rejected(self):
        led = _ledger()
        tight = sz.RiskSettings(**{**TEST_SETTINGS.__dict__, "per_trade_risk": Decimal("100")})
        t = _run(led, settings=tight, costs=TradeCosts(Decimal("10"), Decimal("200")))
        self.assertEqual(t.status, pl.STATUS_REJECTED)
        self.assertEqual(t.reason_code, sz.MIN_LOT_EXCEEDS_RISK)
        self._assert_no_position(led)

    def test_invalid_contract_metadata_is_rejected(self):
        led = _ledger()
        c = sz.ContractMetadata(**{**DEFAULT_CE.__dict__, "lot_size": 0})
        t = _run(led, chain=[eng.ChainRow(c, _quote(c, "50", "50.10"))], stop=_stop(symbol=c.symbol))
        self.assertEqual(t.status, pl.STATUS_REJECTED)
        self.assertIn(sz.CONTRACT_METADATA_INCONSISTENT, [code for _, code in t.rejected])
        self._assert_no_position(led)

    def test_stale_quote_is_rejected(self):
        led = _ledger()
        t = _run(led, chain=[eng.ChainRow(DEFAULT_CE, _quote(DEFAULT_CE, "50", "50.10", age=120))])
        self.assertEqual(t.status, pl.STATUS_REJECTED)
        self.assertEqual(t.reason_code, "NO_SUITABLE_CANDIDATE")
        self.assertIn(sz.QUOTE_STALE, [code for _, code in t.rejected])
        self._assert_no_position(led)

    def test_daily_trade_limit_blocks_second_trade(self):
        led = _ledger()
        one_trade = sz.RiskSettings(**{**TEST_SETTINGS.__dict__, "max_trades_per_day": 1})
        self.assertEqual(_run(led, settings=one_trade).status, pl.STATUS_ADMITTED)
        led.mark(Decimal("44"), NOW + timedelta(minutes=5))  # close the first trade
        other = _contract(22050, "CE", tag="X")
        t = _run(led, settings=one_trade, chain=[eng.ChainRow(other, _quote(other, "60", "60.10"))],
                 stop=_stop(symbol=other.symbol, price="55"))  # quote is fresh at NOW
        self.assertEqual(t.status, pl.STATUS_REJECTED)
        self.assertEqual(t.reason_code, sz.MAX_DAILY_TRADES_REACHED)
        self.assertEqual(led.trade_count, 1)


class PaperLifecycleTests(unittest.TestCase):
    def test_stop_exit_computes_charges_and_net_pnl(self):
        led = _ledger()
        self.assertEqual(_run(led).status, pl.STATUS_ADMITTED)
        qty = led.open.quantity
        lots = qty // 10  # SYNTHETIC lot size of 10 in the test contract
        exit_result = led.mark(Decimal("44"), NOW + timedelta(minutes=5))
        self.assertIsNotNone(exit_result)
        self.assertEqual(exit_result.status, pl.STATUS_CLOSED)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")
        expected_gross = (Decimal("44") - Decimal("50.05")) * qty
        expected_costs = Decimal("15") * lots  # 10 transaction + 5 slippage per lot
        self.assertEqual(exit_result.gross_pnl, expected_gross.quantize(Decimal("0.01")))
        self.assertEqual(exit_result.costs, expected_costs.quantize(Decimal("0.01")))
        self.assertEqual(exit_result.net_pnl, (expected_gross - expected_costs).quantize(Decimal("0.01")))
        self.assertIsNone(led.open)
        self.assertEqual([e["event"] for e in led.journal.events], ["ENTRY", "EXIT"])

    def test_no_exit_while_premium_above_stop(self):
        led = _ledger()
        _run(led)
        self.assertIsNone(led.mark(Decimal("48"), NOW + timedelta(minutes=1)))
        self.assertIsNotNone(led.open)

    def test_end_of_day_exit(self):
        led = _ledger()
        _run(led)
        # NOW + 1 minute is 15:31 IST, past a 15:15 IST cutoff.
        exit_result = led.mark(Decimal("49"), NOW + timedelta(minutes=1), eod_time=datetime_time(15, 15))
        self.assertIsNotNone(exit_result)
        self.assertEqual(exit_result.exit_reason, "EOD_CUTOFF")

    def test_summary_reports_counts_and_pnl(self):
        led = _ledger()
        traces = [_run(led)]
        led.mark(Decimal("44"), NOW + timedelta(minutes=5))
        traces.append(_run(_ledger(), settings=None, bounds=None))
        s = pl.summarise(traces, led)
        self.assertEqual(s["counts"][pl.STATUS_ADMITTED], 1)
        self.assertEqual(s["counts"][pl.STATUS_BLOCKED], 1)
        self.assertEqual(s["closed_trades"], 1)
        self.assertIsNotNone(s["net_pnl"])


class IdempotencyAndRecoveryTests(unittest.TestCase):
    def test_duplicate_candidate_does_not_create_second_position(self):
        led = _ledger()
        self.assertEqual(_run(led).status, pl.STATUS_ADMITTED)
        self.assertEqual(_run(led).status, pl.STATUS_DUPLICATE)
        self.assertEqual(led.trade_count, 1)

    def test_second_candidate_while_position_open_creates_no_position(self):
        led = _ledger()
        _run(led)
        other = _contract(22050, "CE", tag="X")
        t = _run(led, chain=[eng.ChainRow(other, _quote(other, "60", "60.10"))],
                 stop=_stop(symbol=other.symbol, price="55"))
        self.assertNotEqual(t.status, pl.STATUS_ADMITTED)
        self.assertEqual(led.trade_count, 1)

    def test_restart_preserves_open_position_and_duplicate_protection(self):
        led = _ledger()
        _run(led)
        restored = OptionsPaperService.from_state(led.to_state())
        self.assertIsNotNone(restored.open)
        self.assertEqual(restored.open.trace_id, led.open.trace_id)
        self.assertEqual(_run(restored).status, pl.STATUS_DUPLICATE)
        self.assertIsNotNone(restored.mark(Decimal("44"), NOW + timedelta(minutes=5)))
        self.assertEqual(restored.trade_count, 1)

    def test_trace_id_is_deterministic_and_input_sensitive(self):
        a = _run(_ledger(), stop=_stop(price="45"))
        b = _run(_ledger(), stop=_stop(price="45"))
        c = _run(_ledger(), stop=_stop(price="46"))
        self.assertEqual(a.trace_id, b.trace_id)
        self.assertNotEqual(a.trace_id, c.trace_id)

    def test_every_blocked_or_rejected_outcome_leaves_no_position(self):
        scenarios = [
            dict(settings=None, bounds=None),
            dict(stop=ManualStop(None, None, None, None)),
            dict(stop=_stop(source=None)),
            dict(closes=FLAT),
            dict(sentiment="BEARISH"),
        ]
        for kwargs in scenarios:
            led = _ledger()
            _run(led, **kwargs)
            self.assertIsNone(led.open, kwargs)
            self.assertEqual(led.trade_count, 0, kwargs)

    def test_blocked_candidate_is_recorded_and_traceable(self):
        led = _ledger()
        blocked = _run(led, settings=None, bounds=None)
        self.assertEqual(led.repo.get_candidate(blocked.trace_id)["status"], pl.STATUS_BLOCKED)


if __name__ == "__main__":
    unittest.main()
