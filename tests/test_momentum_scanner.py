"""Synthetic tests for the momentum watchlist scanner. No network and no database writes."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import unittest

from src.agents.momentum import (
    WATCHLIST_CANDIDATE,
    WATCHLIST_CANDIDATES,
    InstrumentRef,
    MomentumScanner,
    ScannerConfig,
    ScannerError,
    select_fno_universe,
)
from src.agents.momentum.metrics import percentage_change, relative_strength, relative_volume
from src.agents.momentum.models import (
    WARNING_BENCHMARK,
    WARNING_BENCHMARK_SESSION,
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_RELATIVE_STRENGTH,
    WARNING_TURNOVER,
    WARNING_VOLUME_HISTORY,
    WatchlistCandidate,
)
from src.agents.momentum.rank import build_watchlists
from src.market_data import IST, SYNTHETIC_SOURCE, MarketBar
from src.market_data.session import session_bar_times

SCAN_DAY = date(2024, 1, 15)
AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
FRIDAY = date(2024, 1, 12)
THURSDAY = date(2024, 1, 11)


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


def morning(
    symbol,
    day,
    price,
    volume=100,
    last_close=None,
    last_open=None,
    open_price=None,
    until=(9, 55),
):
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
            candle(
                symbol,
                day,
                bar_time.hour,
                bar_time.minute,
                closed,
                open_price=opened,
                volume=volume,
            )
        )
    return bars


def prior_close(symbol, day, price, volume=100):
    return candle(symbol, day, 15, 25, price, volume=volume)


def weekdays_before(origin, count):
    found = []
    day = origin - timedelta(days=1)
    while len(found) < count:
        if day.weekday() < 5:
            found.append(day)
        day -= timedelta(days=1)
    return found


def fno(symbol, instrument_type="EQUITY"):
    return InstrumentRef(
        symbol=symbol,
        exchange="NSE",
        instrument_type=instrument_type,
        is_fno=True,
        is_active=True,
    )


def ranked_candidate(symbol, change, strength=None, volume_ratio=None, turnover=Decimal("1000")):
    return WatchlistCandidate(
        symbol=symbol,
        scan_timestamp=AS_OF,
        direction="positive" if change > 0 else "negative" if change < 0 else "neutral",
        percentage_change=change,
        change_from_open=change,
        latest_candle_return=change,
        relative_strength=strength,
        relative_volume=volume_ratio,
        approximate_turnover=turnover,
        latest_completed_timestamp=datetime(2024, 1, 15, 9, 55, tzinfo=IST),
        warnings=(),
    )


class UniverseTests(unittest.TestCase):
    def test_only_active_nse_fno_names_remain(self):
        instruments = (
            fno("AAA"),
            InstrumentRef("CASH", is_fno=False, is_active=True),
            InstrumentRef("ASLEEP", is_fno=True, is_active=False),
            InstrumentRef("BSEFNO", exchange="BSE", is_fno=True, is_active=True),
            InstrumentRef("NIFTY", instrument_type="INDEX", is_fno=False, is_active=True),
            fno("NIFTY", instrument_type="INDEX"),
            fno("BANKBAR", instrument_type="INDEX"),
        )

        selected = {item.symbol for item in select_fno_universe(instruments, "NIFTY")}

        self.assertEqual(selected, {"AAA", "BANKBAR"})

    def test_inactive_and_cash_names_do_not_enter_a_scan(self):
        instruments = (
            fno("LIVE"),
            InstrumentRef("CASH", is_fno=False, is_active=True),
            InstrumentRef("ASLEEP", is_fno=True, is_active=False),
        )
        bars = []
        for symbol, last in (("LIVE", Decimal("101")), ("CASH", Decimal("500")), ("ASLEEP", Decimal("500"))):
            bars.extend(morning(symbol, SCAN_DAY, Decimal("100"), last_close=last))
            bars.append(prior_close(symbol, FRIDAY, Decimal("100")))
        result = MomentumScanner().scan(instruments, bars, AS_OF)

        listed = {item.symbol for item in result.long_watchlist + result.short_watchlist + result.unranked}
        self.assertEqual(listed, {"LIVE"})
        self.assertEqual(result.label, WATCHLIST_CANDIDATES)
        self.assertIn("not trade signals", result.note)
        self.assertEqual(result.long_watchlist[0].classification, WATCHLIST_CANDIDATE)


class RankingTests(unittest.TestCase):
    def test_strongest_and_weakest_use_component_tie_breaks(self):
        candidates = (
            ranked_candidate("AAA", Decimal("5"), strength=None, volume_ratio=None),
            ranked_candidate("BBB", Decimal("5"), strength=Decimal("1"), volume_ratio=None),
            ranked_candidate("CCC", Decimal("5"), strength=Decimal("-1"), volume_ratio=Decimal("1")),
            ranked_candidate("DDD", Decimal("5"), strength=Decimal("-1"), volume_ratio=Decimal("3")),
            ranked_candidate("LOW", Decimal("-4")),
        )

        strongest, weakest = build_watchlists(candidates, top_n=4)

        self.assertEqual([item.symbol for item in strongest], ["BBB", "DDD", "CCC", "AAA"])
        self.assertEqual([item.ranking_position for item in strongest], [1, 2, 3, 4])
        self.assertEqual(weakest[0].symbol, "LOW")
        self.assertEqual(weakest[0].watchlist, "weakest")
        self.assertEqual(strongest[0].watchlist, "strongest")

    def test_scan_orders_lists_and_limits_top_n(self):
        config = ScannerConfig(top_n=2)
        instruments = (fno("HIGH"), fno("MID"), fno("SOFT"), fno("LOW"))
        bars = []
        for symbol, last in (
            ("HIGH", Decimal("110")),
            ("MID", Decimal("105")),
            ("SOFT", Decimal("97")),
            ("LOW", Decimal("92")),
        ):
            bars.extend(morning(symbol, SCAN_DAY, Decimal("100"), last_close=last))
            bars.append(prior_close(symbol, FRIDAY, Decimal("100")))

        result = MomentumScanner(config).scan(instruments, bars, AS_OF)

        self.assertEqual([item.symbol for item in result.long_watchlist], ["HIGH", "MID"])
        self.assertEqual([item.symbol for item in result.short_watchlist], ["LOW", "SOFT"])
        self.assertEqual(result.long_watchlist[0].percentage_change, Decimal("10"))
        self.assertEqual(result.short_watchlist[0].percentage_change, Decimal("-8"))
        self.assertEqual(result.long_watchlist[0].direction, "positive")
        self.assertEqual(result.short_watchlist[0].direction, "negative")

    def test_same_inputs_produce_the_same_watchlist(self):
        instruments = (fno("HIGH"), fno("LOW"))
        bars = []
        for symbol, last in (("HIGH", Decimal("110")), ("LOW", Decimal("90"))):
            bars.extend(morning(symbol, SCAN_DAY, Decimal("100"), last_close=last))
            bars.append(prior_close(symbol, FRIDAY, Decimal("100")))
        scanner = MomentumScanner(ScannerConfig(top_n=2))

        self.assertEqual(
            scanner.scan(instruments, bars, AS_OF),
            scanner.scan(instruments, bars, AS_OF),
        )


class MetricTests(unittest.TestCase):
    def test_price_changes_use_previous_close_open_and_latest_candle(self):
        bars = morning(
            "AAA",
            SCAN_DAY,
            Decimal("80"),
            open_price=Decimal("80"),
            last_open=Decimal("90"),
            last_close=Decimal("99"),
        )
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))
        nifty = morning("NIFTY", SCAN_DAY, Decimal("1000"), last_close=Decimal("1010"))
        nifty.append(prior_close("NIFTY", FRIDAY, Decimal("1000")))

        result = MomentumScanner().scan((fno("AAA"),), bars + nifty, AS_OF)
        candidate = result.long_watchlist[0]

        self.assertEqual(candidate.percentage_change, Decimal("-1"))
        self.assertEqual(candidate.change_from_open, Decimal("23.75"))
        self.assertEqual(candidate.latest_candle_return, Decimal("10"))
        self.assertEqual(candidate.direction, "negative")
        self.assertEqual(result.benchmark_percentage_change, Decimal("1"))
        self.assertEqual(candidate.relative_strength, Decimal("-2"))
        self.assertEqual(candidate.latest_completed_timestamp, datetime(2024, 1, 15, 9, 55, tzinfo=IST))

    def test_relative_strength_formula_supports_both_signs(self):
        self.assertEqual(
            relative_strength(Decimal("10"), Decimal("1")),
            Decimal("9"),
        )
        self.assertEqual(
            relative_strength(Decimal("-5"), Decimal("1")),
            Decimal("-6"),
        )
        self.assertIsNone(relative_strength(Decimal("10"), None))
        self.assertEqual(percentage_change(Decimal("110"), Decimal("100")), Decimal("10"))

    def test_missing_benchmark_leaves_relative_strength_empty(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)
        candidate = result.long_watchlist[0]

        self.assertIsNone(candidate.relative_strength)
        self.assertIsNone(result.benchmark_percentage_change)
        self.assertIn(WARNING_BENCHMARK, candidate.warnings)
        self.assertIn(WARNING_RELATIVE_STRENGTH, candidate.warnings)
        self.assertEqual(candidate.percentage_change, Decimal("10"))

    def test_benchmark_from_a_different_session_is_not_paired(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))
        bars.extend(morning("NIFTY", SCAN_DAY, Decimal("1000"), last_close=Decimal("1010")))
        bars.append(prior_close("NIFTY", THURSDAY, Decimal("1000")))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)

        self.assertIsNone(result.long_watchlist[0].relative_strength)
        self.assertIn(WARNING_BENCHMARK_SESSION, result.long_watchlist[0].warnings)
        self.assertEqual(result.benchmark_percentage_change, Decimal("1"))

    def test_relative_volume_uses_the_same_morning_interval(self):
        history = weekdays_before(SCAN_DAY, 20)
        bars = morning("AAA", SCAN_DAY, Decimal("100"), volume=200, last_close=Decimal("110"))
        bars.append(prior_close("AAA", history[0], Decimal("100"), volume=999999))
        for day in history:
            bars.extend(morning("AAA", day, Decimal("100"), volume=100))
            bars.append(candle("AAA", day, 12, 0, Decimal("100"), volume=500000))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)
        candidate = result.long_watchlist[0]

        self.assertEqual(candidate.relative_volume, Decimal("2"))
        self.assertNotIn(WARNING_VOLUME_HISTORY, candidate.warnings)
        self.assertEqual(candidate.percentage_change, Decimal("10"))

    def test_nineteen_sessions_do_not_invent_a_relative_volume(self):
        history = weekdays_before(SCAN_DAY, 20)
        bars = morning("AAA", SCAN_DAY, Decimal("100"), volume=200, last_close=Decimal("110"))
        bars.append(prior_close("AAA", history[0], Decimal("100")))
        for day in history[:19]:
            bars.extend(morning("AAA", day, Decimal("100"), volume=100))
        partial = morning("AAA", history[19], Decimal("100"), volume=100)
        bars.extend(bar for bar in partial if not (bar.timestamp.hour == 9 and bar.timestamp.minute == 15))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)

        self.assertIsNone(result.long_watchlist[0].relative_volume)
        self.assertIn(WARNING_VOLUME_HISTORY, result.long_watchlist[0].warnings)
        self.assertEqual(
            relative_volume(1800, (900,) * 19, 20),
            None,
        )

    def test_liquidity_filter_is_opt_in(self):
        instruments = (fno("THIN"), fno("DEEP"))
        bars = []
        bars.extend(morning("THIN", SCAN_DAY, Decimal("100"), volume=1, last_close=Decimal("110")))
        bars.append(prior_close("THIN", FRIDAY, Decimal("100"), volume=1))
        bars.extend(morning("DEEP", SCAN_DAY, Decimal("100"), volume=1000, last_close=Decimal("105")))
        bars.append(prior_close("DEEP", FRIDAY, Decimal("100")))
        config = ScannerConfig(top_n=2, min_turnover=Decimal("1000"))

        filtered = MomentumScanner(config).scan(instruments, bars, AS_OF)
        unfiltered = MomentumScanner(ScannerConfig(top_n=2)).scan(instruments, bars, AS_OF)

        self.assertEqual([item.symbol for item in filtered.long_watchlist], ["DEEP"])
        self.assertEqual(filtered.filtered_by_liquidity[0].symbol, "THIN")
        self.assertIn(WARNING_TURNOVER, filtered.filtered_by_liquidity[0].warnings)
        self.assertEqual(filtered.filtered_by_liquidity[0].ranking_position, None)
        self.assertEqual([item.symbol for item in unfiltered.long_watchlist], ["THIN", "DEEP"])

    def test_symbol_without_a_previous_close_is_not_ranked(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)

        self.assertEqual(result.long_watchlist, ())
        self.assertEqual(result.unranked[0].symbol, "AAA")
        self.assertIsNone(result.unranked[0].percentage_change)
        self.assertEqual(result.unranked[0].direction, "unavailable")


class AsOfTests(unittest.TestCase):
    def test_ten_oclock_uses_the_0955_candle_and_ignores_the_future(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))
        bars.append(candle("AAA", SCAN_DAY, 10, 0, Decimal("150"), volume=500000))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)
        candidate = result.long_watchlist[0]

        self.assertEqual(candidate.percentage_change, Decimal("10"))
        self.assertEqual(candidate.latest_completed_timestamp.hour, 9)
        self.assertEqual(candidate.latest_completed_timestamp.minute, 55)
        self.assertIn(WARNING_FORMING, candidate.warnings)
        self.assertLess(candidate.approximate_turnover, Decimal("200000"))

    def test_incomplete_0955_candle_is_not_the_latest_price(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), until=(9, 50), last_close=Decimal("104"))
        bars.append(candle("AAA", SCAN_DAY, 9, 55, Decimal("180"), complete=False))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))

        result = MomentumScanner().scan((fno("AAA"),), bars, AS_OF)
        candidate = result.long_watchlist[0]

        self.assertEqual(candidate.percentage_change, Decimal("4"))
        self.assertEqual(candidate.latest_completed_timestamp.minute, 50)
        self.assertIn(WARNING_INCOMPLETE, candidate.warnings)

    def test_scan_at_0945_does_not_use_the_0945_candle(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), until=(9, 40), last_close=Decimal("103"))
        bars.append(candle("AAA", SCAN_DAY, 9, 45, Decimal("180")))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))
        as_of = datetime(2024, 1, 15, 9, 45, tzinfo=IST)

        result = MomentumScanner().scan((fno("AAA"),), bars, as_of)

        self.assertEqual(result.long_watchlist[0].percentage_change, Decimal("3"))
        self.assertEqual(result.long_watchlist[0].latest_completed_timestamp.minute, 40)
        self.assertIn(WARNING_FORMING, result.long_watchlist[0].warnings)

    def test_utc_timestamp_is_read_on_the_kolkata_clock(self):
        bars = morning("AAA", SCAN_DAY, Decimal("100"), last_close=Decimal("110"))
        bars.append(prior_close("AAA", FRIDAY, Decimal("100")))
        as_of = datetime(2024, 1, 15, 4, 30, tzinfo=timezone.utc)

        result = MomentumScanner().scan((fno("AAA"),), bars, as_of)

        self.assertEqual(result.scan_timestamp.time(), time(10, 0))
        self.assertEqual(result.scan_timestamp.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(result.long_watchlist[0].percentage_change, Decimal("10"))

    def test_naive_weekend_and_late_timestamps_are_rejected(self):
        scanner = MomentumScanner()
        with self.assertRaises(ScannerError):
            scanner.scan((), (), datetime(2024, 1, 15, 10, 0))
        with self.assertRaises(ScannerError):
            scanner.scan((), (), datetime(2024, 1, 13, 10, 0, tzinfo=IST))
        with self.assertRaises(ScannerError):
            scanner.scan((), (), datetime(2024, 1, 15, 11, 0, tzinfo=IST))


if __name__ == "__main__":
    unittest.main()
