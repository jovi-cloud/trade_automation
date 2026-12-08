"""Synthetic tests for the market sentiment agent. No network and no database writes."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import unittest

from src.agents.market_sentiment import (
    EVIDENCE_HIGH,
    EVIDENCE_INSUFFICIENT,
    EVIDENCE_LOW,
    EVIDENCE_MODERATE,
    REGIME_BEARISH,
    REGIME_BULLISH,
    REGIME_INSUFFICIENT,
    REGIME_NEUTRAL,
    MarketSentimentAgent,
    SentimentConfig,
    SentimentError,
)
from src.agents.market_sentiment.models import (
    BENCHMARK_UNAVAILABLE,
    RULE_BEARISH,
    RULE_BENCHMARK_UNCHANGED,
    RULE_BULLISH,
    RULE_INSUFFICIENT_BENCHMARK,
    RULE_INSUFFICIENT_BREADTH,
    RULE_POSITIVE_WITHOUT_BREADTH,
    WARNING_EXCLUDED,
)
from src.agents.momentum import InstrumentRef
from src.agents.momentum.models import WARNING_FORMING, WARNING_INCOMPLETE, WARNING_INVALID
from src.market_data import IST, SYNTHETIC_SOURCE, MarketBar
from src.market_data.session import session_bar_times

SCAN_DAY = date(2024, 1, 15)
AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
FRIDAY = date(2024, 1, 12)


def candle(symbol, day, hour, minute, close, open_price=None, volume=100, complete=True):
    opened = close if open_price is None else open_price
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe="5m",
        timestamp=datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST),
        open=opened,
        high=max(opened, close),
        low=min(opened, close),
        close=close,
        volume=volume,
        source=SYNTHETIC_SOURCE,
        is_complete=complete,
    )


def morning(symbol, day, price, last_close=None, last_open=None, open_price=None, until=(9, 55)):
    bars = []
    times = [
        bar_time
        for bar_time in session_bar_times(day)
        if (bar_time.hour, bar_time.minute) <= until
    ]
    for bar_time in times:
        is_last = bar_time == times[-1]
        is_open = (bar_time.hour, bar_time.minute) == (9, 15)
        opened = price
        closed = price
        if is_open and open_price is not None:
            opened = open_price
            closed = open_price
        if is_last:
            opened = price if last_open is None else last_open
            closed = price if last_close is None else last_close
        bars.append(
            candle(symbol, day, bar_time.hour, bar_time.minute, closed, open_price=opened)
        )
    return bars


def with_prior(symbol, day, price, last_close=None, last_open=None, open_price=None, until=(9, 55)):
    return morning(
        symbol,
        day,
        price,
        last_close=last_close,
        last_open=last_open,
        open_price=open_price,
        until=until,
    ) + [candle(symbol, FRIDAY, 15, 25, price)]


def fno(symbol):
    return InstrumentRef(symbol=symbol, is_fno=True, is_active=True)


def small_config(**overrides):
    values = {
        "minimum_breadth_sample": 3,
        "high_evidence_sample": 3,
    }
    values.update(overrides)
    return SentimentConfig(**values)


class SentimentTests(unittest.TestCase):
    def test_bullish_benchmark_and_positive_breadth(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("108")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.regime, REGIME_BULLISH)
        self.assertEqual(result.rule, RULE_BULLISH)
        self.assertEqual(result.evidence_quality, EVIDENCE_HIGH)
        self.assertEqual(result.benchmark.previous_close_change, Decimal("10"))
        self.assertEqual(result.benchmark.direction, "positive")
        self.assertEqual(result.breadth.advancing, 3)
        self.assertEqual(result.breadth.advancing_percent, Decimal("100"))
        self.assertEqual(result.breadth.excluded_count, 0)
        self.assertIn("60", result.rationale)
        self.assertIn("not a trade signal", result.note)

    def test_bearish_benchmark_and_negative_breadth(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("90"))
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("95")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.regime, REGIME_BEARISH)
        self.assertEqual(result.rule, RULE_BEARISH)
        self.assertEqual(result.benchmark.previous_close_change, Decimal("-10"))
        self.assertEqual(result.benchmark.direction, "negative")
        self.assertEqual(result.breadth.declining, 3)
        self.assertEqual(result.breadth.declining_percent, Decimal("100"))

    def test_mixed_breadth_does_not_confirm_a_positive_benchmark(self):
        instruments = (fno("UP"), fno("DOWN"), fno("FLAT"), fno("ALSO"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.extend(with_prior("UP", SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        bars.extend(with_prior("DOWN", SCAN_DAY, Decimal("100"), last_close=Decimal("90")))
        bars.extend(with_prior("FLAT", SCAN_DAY, Decimal("100"), last_close=Decimal("100")))
        bars.extend(with_prior("ALSO", SCAN_DAY, Decimal("100"), last_close=Decimal("100")))

        result = MarketSentimentAgent(
            small_config(minimum_breadth_sample=4, high_evidence_sample=4)
        ).assess(instruments, bars, AS_OF)

        self.assertEqual(result.regime, REGIME_NEUTRAL)
        self.assertEqual(result.rule, RULE_POSITIVE_WITHOUT_BREADTH)
        self.assertEqual(result.breadth.advancing_percent, Decimal("25"))
        self.assertEqual(result.breadth.declining_percent, Decimal("25"))
        self.assertEqual(result.breadth.neutral_percent, Decimal("50"))
        self.assertEqual(
            result.breadth.advancing_percent
            + result.breadth.declining_percent
            + result.breadth.neutral_percent,
            Decimal("100"),
        )

    def test_a_green_last_candle_does_not_make_an_unchanged_nifty_bullish(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior(
            "NIFTY",
            SCAN_DAY,
            Decimal("100"),
            last_open=Decimal("99"),
            last_close=Decimal("100"),
        )
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("50"), last_close=Decimal("60")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.benchmark.previous_close_change, Decimal("0"))
        self.assertGreater(result.benchmark.latest_candle_return, Decimal("0"))
        self.assertEqual(result.benchmark.direction, "neutral")
        self.assertEqual(result.regime, REGIME_NEUTRAL)
        self.assertEqual(result.rule, RULE_BENCHMARK_UNCHANGED)
        self.assertEqual(result.breadth.advancing_percent, Decimal("100"))

    def test_missing_nifty_is_unavailable_and_not_invented(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = []
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("110")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.benchmark.status, BENCHMARK_UNAVAILABLE)
        self.assertIsNone(result.benchmark.previous_close_change)
        self.assertIsNone(result.benchmark.change_from_open)
        self.assertIsNone(result.benchmark.latest_candle_return)
        self.assertEqual(result.regime, REGIME_INSUFFICIENT)
        self.assertEqual(result.rule, RULE_INSUFFICIENT_BENCHMARK)
        self.assertEqual(result.evidence_quality, EVIDENCE_INSUFFICIENT)
        self.assertEqual(result.breadth.advancing, 3)

    def test_too_few_valid_stocks_are_insufficient(self):
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.extend(with_prior("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110")))

        result = MarketSentimentAgent().assess((fno("AAA"),), bars, AS_OF)

        self.assertEqual(result.regime, REGIME_INSUFFICIENT)
        self.assertEqual(result.rule, RULE_INSUFFICIENT_BREADTH)
        self.assertEqual(result.evidence_quality, EVIDENCE_INSUFFICIENT)
        self.assertEqual(result.breadth.counted, 1)
        self.assertEqual(result.benchmark.previous_close_change, Decimal("10"))

    def test_invalid_and_non_fno_names_are_excluded_from_the_denominator(self):
        instruments = (
            fno("AAA"),
            fno("BBB"),
            fno("BAD"),
            InstrumentRef("CASH", is_fno=False, is_active=True),
            InstrumentRef("ASLEEP", is_fno=True, is_active=False),
        )
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.extend(with_prior("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        bars.extend(with_prior("BBB", SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        bars.extend(with_prior("CASH", SCAN_DAY, Decimal("100"), last_close=Decimal("150")))
        bars.append(candle("BAD", FRIDAY, 15, 25, Decimal("100")))
        bars.append(
            MarketBar(
                symbol="BAD",
                exchange="NSE",
                timeframe="5m",
                timestamp=datetime(2024, 1, 15, 9, 55, tzinfo=IST),
                open=Decimal("10"),
                high=Decimal("8"),
                low=Decimal("12"),
                close=Decimal("9"),
                volume=100,
                source=SYNTHETIC_SOURCE,
                is_complete=True,
            )
        )

        result = MarketSentimentAgent(small_config(minimum_breadth_sample=2)).assess(
            instruments, bars, AS_OF
        )

        self.assertEqual(result.breadth.eligible_count, 3)
        self.assertEqual(result.breadth.counted, 2)
        self.assertEqual(result.breadth.excluded_count, 1)
        self.assertEqual(result.breadth.excluded_symbols, ("BAD",))
        self.assertEqual(result.breadth.advancing_percent, Decimal("100"))
        self.assertIn(WARNING_EXCLUDED, result.warnings)
        self.assertIn(WARNING_INVALID, result.warnings)
        self.assertEqual(result.regime, REGIME_BULLISH)

    def test_neutral_stocks_are_counted_and_not_treated_as_advances(self):
        instruments = (fno("UP"), fno("FLAT"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("100"))
        bars.extend(with_prior("UP", SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        bars.extend(with_prior("FLAT", SCAN_DAY, Decimal("100"), last_close=Decimal("100")))

        result = MarketSentimentAgent(small_config(minimum_breadth_sample=2)).assess(
            instruments, bars, AS_OF
        )

        self.assertEqual(result.breadth.advancing, 1)
        self.assertEqual(result.breadth.declining, 0)
        self.assertEqual(result.breadth.neutral, 1)
        self.assertEqual(result.breadth.neutral_percent, Decimal("50"))
        self.assertEqual(result.regime, REGIME_NEUTRAL)
        self.assertEqual(result.rule, RULE_BENCHMARK_UNCHANGED)

    def test_incomplete_and_future_candles_do_not_move_the_close(self):
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), until=(9, 50), last_close=Decimal("104"))
        bars.append(candle("NIFTY", SCAN_DAY, 9, 55, Decimal("180"), complete=False))
        bars.append(candle("NIFTY", SCAN_DAY, 10, 0, Decimal("250")))
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("110")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.benchmark.previous_close_change, Decimal("4"))
        self.assertEqual(result.benchmark.latest_completed_timestamp.minute, 50)
        self.assertIn(WARNING_INCOMPLETE, result.benchmark.warnings)
        self.assertIn(WARNING_FORMING, result.benchmark.warnings)
        self.assertEqual(result.evidence_quality, EVIDENCE_LOW)

    def test_utc_as_of_is_interpreted_in_kolkata(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        for symbol in instruments:
            bars.extend(with_prior(symbol.symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        as_of = datetime(2024, 1, 15, 4, 30, tzinfo=timezone.utc)

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, as_of)

        self.assertEqual(result.as_of.time(), time(10, 0))
        self.assertEqual(result.as_of.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(result.regime, REGIME_BULLISH)

    def test_naive_as_of_is_rejected(self):
        with self.assertRaises(SentimentError):
            MarketSentimentAgent().assess((), (), datetime(2024, 1, 15, 10, 0))

    def test_three_names_are_moderate_until_the_high_sample_is_met(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("110")))
        config = SentimentConfig(minimum_breadth_sample=3, high_evidence_sample=20)

        result = MarketSentimentAgent(config).assess(instruments, bars, AS_OF)

        self.assertEqual(result.regime, REGIME_BULLISH)
        self.assertEqual(result.evidence_quality, EVIDENCE_MODERATE)

    def test_partial_benchmark_session_lowers_evidence(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = [
            candle("NIFTY", FRIDAY, 15, 25, Decimal("100")),
            candle("NIFTY", SCAN_DAY, 9, 15, Decimal("100")),
            candle("NIFTY", SCAN_DAY, 9, 55, Decimal("110"), open_price=Decimal("100")),
        ]
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("110")))

        result = MarketSentimentAgent(small_config()).assess(instruments, bars, AS_OF)

        self.assertEqual(result.regime, REGIME_BULLISH)
        self.assertEqual(result.evidence_quality, EVIDENCE_LOW)
        self.assertEqual(result.benchmark.change_from_open, Decimal("10"))
        self.assertEqual(result.benchmark.latest_candle_return, Decimal("10"))

    def test_repeated_assessment_is_identical(self):
        instruments = (fno("AAA"), fno("BBB"), fno("CCC"))
        bars = with_prior("NIFTY", SCAN_DAY, Decimal("100"), last_close=Decimal("90"))
        for symbol in ("AAA", "BBB", "CCC"):
            bars.extend(with_prior(symbol, SCAN_DAY, Decimal("100"), last_close=Decimal("90")))
        agent = MarketSentimentAgent(small_config())

        self.assertEqual(
            agent.assess(instruments, bars, AS_OF),
            agent.assess(instruments, bars, AS_OF),
        )


if __name__ == "__main__":
    unittest.main()
