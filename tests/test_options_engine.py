"""Synthetic scenario tests for the NIFTY options opportunity engine.

All bars, option metadata, quotes, bounds and costs are SYNTHETIC_TEST fixtures.
They do not reflect real market data, approved risk ranges or real charges.
"""

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from src.market_data.models import MarketBar, VOLUME_AVAILABLE, VOLUME_UNAVAILABLE
from src.operational_risk import option_sizing as sz
from src.options_engine import engine as eng
from src.options_engine import underlying as und
from src.risk.config import TradeCosts

NOW = datetime(2030, 1, 4, 10, 0, tzinfo=timezone.utc)
START = datetime(2030, 1, 4, 4, 0, tzinfo=timezone.utc)  # 09:30 IST
SYM = "NIFTY 50"


def _bars(closes, *, volume=1000, volume_status=VOLUME_AVAILABLE, complete=True, spread=Decimal("1")):
    if volume_status == VOLUME_UNAVAILABLE:
        volume = 0  # models require zero volume when unavailable
    out = []
    prev = Decimal(closes[0])
    for i, c in enumerate(closes):
        close = Decimal(c)
        open_ = prev
        high = max(open_, close) + spread / 2
        low = min(open_, close) - spread / 2
        out.append(
            MarketBar(
                symbol=SYM,
                exchange="NSE",
                timeframe="5m",
                timestamp=START + timedelta(minutes=5 * i),
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume,
                source="synthetic",
                is_complete=complete,
                volume_status=volume_status,
            )
        )
        prev = close
    return out


BULL = [Decimal(v) for v in (22000, 22010, 22020, 22030, 22045, 22060, 22080, 22100, 22120, 22140, 22160, 22180)]
BEAR = list(reversed(BULL))
FLAT = [Decimal(v) for v in (22000, 22005, 21998, 22003, 21999, 22002, 22000, 21997, 22004, 22001, 22000, 22002)]
SPOT = Decimal("22180")
EXPIRY_NEAR = date(2030, 1, 9)
EXPIRY_FAR = date(2030, 1, 30)


def _contract(strike, option_type, expiry=EXPIRY_NEAR, tag=""):
    return sz.ContractMetadata(
        symbol=f"SYNTH_{option_type}_{expiry.isoformat()}_{strike}{tag}",
        underlying="NIFTY",
        option_type=option_type,
        expiry=expiry,
        strike=Decimal(strike),
        lot_size=10,
        multiplier=Decimal("1"),
        tick_size=Decimal("0.05"),
        as_of=NOW - timedelta(days=1),
    )


def _quote(contract, bid, ask, *, age=2, volume=5000):
    return sz.OptionQuote(
        symbol=contract.symbol,
        bid=Decimal(bid),
        ask=Decimal(ask),
        quote_time=NOW - timedelta(seconds=age),
        volume=volume,
        open_interest=None,
    )


def _ctx(closes=BULL, **kwargs):
    return und.assess_underlying(_bars(closes, **kwargs))


class UnderlyingContextTests(unittest.TestCase):
    def test_bullish_series_gives_bullish_bias(self):
        ctx = _ctx(BULL)
        self.assertEqual(ctx.quality, und.QUALITY_OK)
        self.assertEqual(ctx.bias, und.BIAS_BULLISH)
        self.assertEqual(ctx.factors["trend"], und.SIG_BULLISH)
        self.assertGreater(ctx.momentum_pct, 0)
        self.assertIsNotNone(ctx.vwap)
        self.assertEqual(ctx.last_close, SPOT)

    def test_bearish_series_gives_bearish_bias(self):
        ctx = _ctx(BEAR)
        self.assertEqual(ctx.bias, und.BIAS_BEARISH)
        self.assertEqual(ctx.factors["momentum"], und.SIG_BEARISH)

    def test_flat_series_gives_neutral_not_directional(self):
        ctx = _ctx(FLAT)
        self.assertIn(ctx.bias, (und.BIAS_NEUTRAL, und.BIAS_CONFLICTING))
        self.assertNotIn(ctx.bias, (und.BIAS_BULLISH, und.BIAS_BEARISH))

    def test_missing_volume_makes_vwap_unavailable_not_zero(self):
        ctx = _ctx(BULL, volume_status=VOLUME_UNAVAILABLE)
        self.assertIsNone(ctx.vwap)
        self.assertEqual(ctx.factors["price_vs_vwap"], und.SIG_UNAVAILABLE)
        self.assertIn("vwap_unavailable_volume", ctx.warnings)
        self.assertEqual(ctx.bias, und.BIAS_BULLISH)  # two remaining factors still agree

    def test_insufficient_bars(self):
        ctx = und.assess_underlying(_bars(BULL[:4]))
        self.assertEqual(ctx.quality, und.QUALITY_INSUFFICIENT)
        self.assertEqual(ctx.bias, und.BIAS_NONE)

    def test_forming_candle_is_rejected_as_invalid(self):
        bars = _bars(BULL)
        bars[-1] = MarketBar(**{**bars[-1].__dict__, "is_complete": False})
        ctx = und.assess_underlying(bars)
        self.assertEqual(ctx.quality, und.QUALITY_INVALID)
        self.assertEqual(ctx.bias, und.BIAS_NONE)

    def test_contradictory_ohlc_is_invalid(self):
        bars = _bars(BULL)
        bars[3] = MarketBar(**{**bars[3].__dict__, "high": bars[3].low - Decimal("1")})
        self.assertEqual(und.assess_underlying(bars).quality, und.QUALITY_INVALID)

    def test_non_increasing_timestamps_are_invalid(self):
        bars = _bars(BULL)
        bars[5] = MarketBar(**{**bars[5].__dict__, "timestamp": bars[4].timestamp})
        self.assertEqual(und.assess_underlying(bars).quality, und.QUALITY_INVALID)

    def test_conflicting_sentiment_turns_bias_conflicting(self):
        ctx = und.assess_underlying(_bars(BULL), sentiment_regime="BEARISH")
        self.assertEqual(ctx.bias, und.BIAS_CONFLICTING)

    def test_missing_sentiment_is_recorded_as_unavailable(self):
        ctx = und.assess_underlying(_bars(BULL))
        self.assertIn("sentiment_unavailable", ctx.warnings)
        self.assertEqual(ctx.bias, und.BIAS_BULLISH)


class EngineTests(unittest.TestCase):
    def _report(self, rows, closes=BULL, **kw):
        ctx = und.assess_underlying(_bars(closes))
        return eng.evaluate_chain(rows, ctx, spot=SPOT, now=NOW, **kw)

    def test_bullish_selects_ce_only(self):
        ce = _contract(22200, "CE")
        pe = _contract(22200, "PE")
        rep = self._report([
            eng.ChainRow(ce, _quote(ce, "40.00", "40.50")),
            eng.ChainRow(pe, _quote(pe, "41.00", "41.50")),
        ])
        self.assertEqual(rep.required_option_type, "CE")
        self.assertEqual(rep.selected.option_type, "CE")
        self.assertEqual(len(rep.rejected), 1)
        self.assertEqual(rep.rejected[0].rejection_code, eng.OPTION_TYPE_MISMATCH)

    def test_bearish_selects_pe_only(self):
        ctx = und.assess_underlying(_bars(BEAR))
        pe = _contract(22100, "PE")
        ce = _contract(22100, "CE")
        rep = eng.evaluate_chain(
            [eng.ChainRow(pe, _quote(pe, "30", "30.30")), eng.ChainRow(ce, _quote(ce, "30", "30.30"))],
            ctx, spot=SPOT, now=NOW,
        )
        self.assertEqual(rep.selected.option_type, "PE")

    def test_conflicting_or_neutral_gives_no_candidates(self):
        ctx = und.assess_underlying(_bars(BULL), sentiment_regime="BEARISH")
        ce = _contract(22200, "CE")
        rep = eng.evaluate_chain([eng.ChainRow(ce, _quote(ce, "40", "40.5"))], ctx, spot=SPOT, now=NOW)
        self.assertIsNone(rep.selected)
        self.assertEqual(rep.rejected[0].rejection_code, eng.DIRECTION_NOT_SUPPORTED)

    def test_invalid_underlying_blocks_all_and_reports_reason(self):
        bars = _bars(BULL)
        bars[-1] = MarketBar(**{**bars[-1].__dict__, "is_complete": False})
        ctx = und.assess_underlying(bars)
        ce = _contract(22200, "CE")
        rep = eng.evaluate_chain([eng.ChainRow(ce, _quote(ce, "40", "40.5"))], ctx, spot=SPOT, now=NOW)
        self.assertIsNone(rep.selected)
        self.assertEqual(rep.rejected[0].rejection_code, eng.UNDERLYING_NOT_USABLE)

    def test_ranking_prefers_tighter_spread_and_is_deterministic(self):
        a = _contract(22100, "CE", tag="A")
        b = _contract(22100, "CE", tag="B")
        rows = [
            eng.ChainRow(a, _quote(a, "50.00", "50.80")),   # wider
            eng.ChainRow(b, _quote(b, "50.00", "50.10")),   # tighter
        ]
        r1 = self._report(rows)
        r2 = self._report(list(reversed(rows)))
        self.assertEqual(r1.selected.symbol, b.symbol)
        self.assertEqual(r1.selected.symbol, r2.selected.symbol)
        self.assertEqual([c.symbol for c in r1.candidates], [c.symbol for c in r2.candidates])
        self.assertEqual([c.rank for c in r1.candidates], [1, 2])

    def test_cheap_far_otm_is_rejected_not_selected(self):
        near = _contract(22150, "CE")
        far = _contract(22900, "CE")  # about 3.2% OTM, beyond the 3.0% limit
        rep = self._report([
            eng.ChainRow(far, _quote(far, "2.00", "2.05")),
            eng.ChainRow(near, _quote(near, "45.00", "45.40")),
        ])
        self.assertEqual(rep.selected.symbol, near.symbol)
        self.assertEqual(rep.rejected[0].rejection_code, eng.STRIKE_TOO_FAR_OTM)

    def test_cheapness_alone_does_not_win(self):
        cheap_wide = _contract(22100, "CE", tag="C")
        fair = _contract(22100, "CE", tag="F")
        rep = self._report([
            eng.ChainRow(cheap_wide, _quote(cheap_wide, "5.00", "6.50")),   # cheap but wide
            eng.ChainRow(fair, _quote(fair, "50.00", "50.10")),
        ])
        self.assertEqual(rep.selected.symbol, fair.symbol)

    def test_multiple_expiries_are_both_evaluated(self):
        near = _contract(22100, "CE", expiry=EXPIRY_NEAR)
        far = _contract(22100, "CE", expiry=EXPIRY_FAR)
        rep = self._report([
            eng.ChainRow(near, _quote(near, "50", "50.10")),
            eng.ChainRow(far, _quote(far, "70", "70.10")),
        ])
        self.assertEqual({c.expiry for c in rep.candidates}, {EXPIRY_NEAR, EXPIRY_FAR})

    def test_expiry_outside_window_rejected(self):
        far = _contract(22100, "CE", expiry=date(2031, 6, 1))
        rep = self._report([eng.ChainRow(far, _quote(far, "50", "50.10"))])
        self.assertEqual(rep.rejected[0].rejection_code, eng.EXPIRY_OUT_OF_WINDOW)

    def test_poor_liquidity_rejected(self):
        c = _contract(22100, "CE")
        rep = self._report([eng.ChainRow(c, _quote(c, "50", "50.10", volume=10))])
        self.assertEqual(rep.rejected[0].rejection_code, sz.LIQUIDITY_INSUFFICIENT)

    def test_wide_spread_rejected(self):
        c = _contract(22100, "CE")
        rep = self._report([eng.ChainRow(c, _quote(c, "40", "45"))])
        self.assertEqual(rep.rejected[0].rejection_code, sz.SPREAD_TOO_WIDE)

    def test_stale_quote_rejected(self):
        c = _contract(22100, "CE")
        rep = self._report([eng.ChainRow(c, _quote(c, "50", "50.10", age=120))])
        self.assertEqual(rep.rejected[0].rejection_code, sz.QUOTE_STALE)

    def test_missing_metadata_rejected_and_quote_only_is_unidentified(self):
        c = _contract(22100, "CE")
        rep = self._report([
            eng.ChainRow(None, None),
            eng.ChainRow(None, _quote(c, "50", "50.10")),
        ])
        codes = [r.rejection_code for r in rep.rejected]
        self.assertIn(sz.CONTRACT_METADATA_MISSING, codes)
        self.assertIn(eng.UNIDENTIFIED_CONTRACT, codes)

    def test_stale_metadata_rejected(self):
        c = sz.ContractMetadata(**{**_contract(22100, "CE").__dict__, "as_of": NOW - timedelta(days=30)})
        rep = self._report([eng.ChainRow(c, _quote(c, "50", "50.10"))])
        self.assertEqual(rep.rejected[0].rejection_code, sz.CONTRACT_METADATA_STALE)

    def test_no_suitable_candidate_summary(self):
        rep = self._report([])
        self.assertIsNone(rep.selected)
        self.assertEqual(rep.summary, "No suitable candidate")

    def test_missing_open_interest_is_unavailable_not_zero(self):
        c = _contract(22100, "CE")
        rep = self._report([eng.ChainRow(c, _quote(c, "50", "50.10"), open_interest=None)])
        cand = rep.selected
        self.assertIsNone(cand.components["open_interest"])
        self.assertIsNone(cand.open_interest)
        self.assertTrue(any("unavailable" in r for r in cand.rationale))

    def test_candidate_carries_required_output_fields(self):
        c = _contract(22100, "CE")
        rep = self._report([eng.ChainRow(c, _quote(c, "50", "50.10"), open_interest=20000)])
        s = rep.selected
        self.assertEqual(s.option_type, "CE")
        self.assertEqual(s.expiry, EXPIRY_NEAR)
        self.assertEqual(s.strike, Decimal("22100"))
        self.assertEqual(s.premium_mid, Decimal("50.05"))
        self.assertEqual(s.quote_time, NOW - timedelta(seconds=2))
        self.assertEqual(rep.underlying.bias, und.BIAS_BULLISH)
        self.assertTrue(s.rationale)


class SizingIntegrationTests(unittest.TestCase):
    SETTINGS = sz.RiskSettings(
        per_trade_risk=Decimal("1000"), daily_loss_ceiling=Decimal("3000"), max_trades_per_day=3,
        max_open_positions=1, max_exposure=Decimal("100000"), max_spread_pct=Decimal("2"),
        min_volume=100, max_quote_age_seconds=10, max_metadata_age_days=7,
    )
    BOUNDS = sz.RiskSettingBounds(
        per_trade_risk=(Decimal("100"), Decimal("5000")), daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
        max_trades_per_day=(1, 10), max_open_positions=(1, 3), max_exposure=(Decimal("10000"), Decimal("500000")),
        max_spread_pct=(Decimal("0.5"), Decimal("5")), min_volume=(1, 1000),
        max_quote_age_seconds=(1, 30), max_metadata_age_days=(1, 30),
    )
    COSTS = TradeCosts(Decimal("10"), Decimal("5"))

    def _candidate(self):
        c = _contract(22100, "CE")
        rep = eng.evaluate_chain(
            [eng.ChainRow(c, _quote(c, "50", "50.10"))], und.assess_underlying(_bars(BULL)),
            spot=SPOT, now=NOW,
        )
        return rep.selected

    def _call(self, cand, **kw):
        args = dict(stop_premium=Decimal("45"), now=NOW, settings=self.SETTINGS, bounds=self.BOUNDS,
                    cost_per_lot=self.COSTS, trades_today=0, open_positions=0,
                    daily_realized_loss=Decimal("0"), open_exposure=Decimal("0"))
        args.update(kw)
        return eng.size_selected(cand, **args)

    def test_sized_when_approved_inputs_present(self):
        res = self._call(self._candidate())
        self.assertEqual(res.status, "SIZED")
        self.assertEqual(res.decision.quantity % 10, 0)

    def test_blocked_without_approved_risk_settings_engine_still_ranks(self):
        cand = self._candidate()
        self.assertEqual(cand.status, "CANDIDATE")  # ranking still produced a candidate
        res = self._call(cand, settings=None, bounds=None)
        self.assertEqual(res.status, "BLOCKED")
        self.assertEqual(res.reason_code, sz.RISK_RANGE_NOT_APPROVED)

    def test_blocked_without_cost_inputs(self):
        res = self._call(self._candidate(), cost_per_lot=None)
        self.assertEqual(res.status, "BLOCKED")

    def test_unapproved_bound_blocks_via_sizing_not_bypassed(self):
        bounds = sz.RiskSettingBounds(**{**self.BOUNDS.__dict__, "per_trade_risk": None})
        res = self._call(self._candidate(), bounds=bounds)
        self.assertEqual(res.status, "BLOCKED")

    def test_risk_limit_rejection_is_rejected_not_blocked(self):
        res = self._call(self._candidate(), daily_realized_loss=Decimal("2999"))
        self.assertEqual(res.status, "REJECTED")
        self.assertEqual(res.reason_code, sz.DAILY_LOSS_LIMIT_EXCEEDED)

    def test_no_candidate_is_rejected(self):
        empty = eng.CandidateEvaluation(status="REJECTED", symbol=None, option_type=None, expiry=None,
                                        strike=None, premium_mid=None, bid=None, ask=None, quote_time=None,
                                        spread_pct=None, volume=None, open_interest=None, moneyness_pct=None,
                                        days_to_expiry=None)
        self.assertEqual(self._call(empty).status, "REJECTED")


if __name__ == "__main__":
    unittest.main()
