"""Momentum watchlist scanner.

This reads candles the caller already has. It does not contact a data vendor
and it does not place orders. The output is a watchlist of candidates, not
a confirmed setup or a trade signal.
"""

from dataclasses import replace
from datetime import datetime

from src.agents.momentum.config import ScannerConfig
from src.agents.momentum.errors import ScannerError
from src.agents.momentum.metrics import metrics_for_snapshot
from src.agents.momentum.models import (
    RESULT_NOTE,
    WARNING_TURNOVER,
    WATCHLIST_CANDIDATE,
    WATCHLIST_CANDIDATES,
    WATCHLIST_FILTERED,
    WATCHLIST_UNRANKED,
    ScanResult,
    WatchlistCandidate,
    freeze_warnings,
)
from src.agents.momentum.prepare import build_snapshot, index_visible_bars
from src.agents.momentum.rank import build_watchlists
from src.agents.momentum.universe import select_fno_universe
from src.market_data.session import IST, is_weekend, require_aware


def require_scan_timestamp(as_of, config):
    """Return as_of in Asia/Kolkata when it falls inside the selection window."""
    if not isinstance(as_of, datetime) or as_of.tzinfo is None:
        raise ScannerError(
            "as_of must be timezone-aware. The computer's local zone is not used."
        )
    local = require_aware(as_of, "as_of")
    if is_weekend(local.date()):
        raise ScannerError("as_of falls on a weekend in Asia/Kolkata")
    clock = local.time()
    if clock < config.window_start or clock > config.window_end:
        raise ScannerError(
            "as_of must be between 09:45 and 10:00 Asia/Kolkata inclusive"
        )
    return local


class MomentumScanner:
    """Build strongest and weakest F&O watchlists from completed 5-minute bars."""

    def __init__(self, config=None):
        self.config = config if config is not None else ScannerConfig()

    def scan(self, instruments, bars, as_of, benchmark_bars=(), *, previous_closes=None):
        """Scan instruments with bars visible at as_of.

        benchmark_bars are optional extra candles for the benchmark symbol.
        Bars for that symbol may also be included in bars. NIFTY is not
        assumed to exist in the instrument list.
        """
        config = self.config
        scan_time = require_scan_timestamp(as_of, config)
        universe = select_fno_universe(instruments, config.benchmark_symbol)
        visible, dropped = index_visible_bars(
            tuple(bars) + tuple(benchmark_bars),
            scan_time,
        )
        benchmark = build_snapshot(
            config.benchmark_symbol,
            visible.get(config.benchmark_symbol, {}),
            scan_time,
            config,
            dropped.get(config.benchmark_symbol, ()),
            previous_closes=previous_closes,
        )
        benchmark_metrics = metrics_for_snapshot(
            benchmark,
            benchmark,
            config.relative_volume_sessions,
        )
        rankable = []
        unranked = []
        for instrument in universe:
            snapshot = build_snapshot(
                instrument.symbol,
                visible.get(instrument.symbol, {}),
                scan_time,
                config,
                dropped.get(instrument.symbol, ()),
                previous_closes=previous_closes,
            )
            measured = metrics_for_snapshot(
                snapshot,
                benchmark,
                config.relative_volume_sessions,
            )
            candidate = _candidate(snapshot, measured, scan_time)
            if measured["percentage_change"] is None:
                unranked.append(
                    replace(candidate, watchlist=WATCHLIST_UNRANKED, ranking_position=None)
                )
            else:
                rankable.append(candidate)

        filtered = []
        eligible = []
        minimum = config.min_turnover
        for candidate in rankable:
            if minimum is not None and (
                candidate.approximate_turnover is None
                or candidate.approximate_turnover < minimum
            ):
                filtered.append(
                    replace(
                        candidate,
                        watchlist=WATCHLIST_FILTERED,
                        ranking_position=None,
                        warnings=freeze_warnings(
                            candidate.warnings + (WARNING_TURNOVER,)
                        ),
                    )
                )
            else:
                eligible.append(candidate)

        long_list, short_list = build_watchlists(eligible, config.top_n)
        return ScanResult(
            label=WATCHLIST_CANDIDATES,
            note=RESULT_NOTE,
            scan_timestamp=scan_time,
            timeframe=config.timeframe,
            benchmark_symbol=config.benchmark_symbol,
            benchmark_percentage_change=benchmark_metrics["benchmark_percentage_change"],
            benchmark_warnings=benchmark.warnings,
            long_watchlist=long_list,
            short_watchlist=short_list,
            unranked=tuple(unranked),
            filtered_by_liquidity=tuple(filtered),
        )

    def scan_registered_universe(self, repository, bars, as_of, benchmark_bars=()):
        """Load active NSE F&O names from the repository, then scan those bars.

        The repository is not asked to commit. Benchmark candles still have
        to be supplied; listing F&O instruments does not create NIFTY.
        """
        rows = repository.list_active_nse_fno_instruments()
        return self.scan(rows, bars, as_of, benchmark_bars)


def _candidate(snapshot, measured, scan_time):
    return WatchlistCandidate(
        symbol=snapshot.symbol,
        scan_timestamp=scan_time,
        direction=measured["direction"],
        percentage_change=measured["percentage_change"],
        change_from_open=measured["change_from_open"],
        latest_candle_return=measured["latest_candle_return"],
        relative_strength=measured["relative_strength"],
        relative_volume=measured["relative_volume"],
        approximate_turnover=measured["approximate_turnover"],
        latest_completed_timestamp=snapshot.latest_timestamp,
        warnings=measured["warnings"],
        classification=WATCHLIST_CANDIDATE,
    )
