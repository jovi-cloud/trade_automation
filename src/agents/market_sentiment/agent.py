"""Orchestrate a deterministic NSE market-sentiment assessment.

The agent does not call a model, a vendor, or the order path. NIFTY candles
must be supplied. Missing benchmark or breadth data stays unavailable.
"""

from datetime import datetime

from src.agents.momentum.prepare import build_snapshot, index_visible_bars
from src.agents.momentum.universe import select_fno_universe
from src.agents.market_sentiment.benchmark import assess_benchmark
from src.agents.market_sentiment.breadth import assess_breadth
from src.agents.market_sentiment.config import SentimentConfig
from src.agents.market_sentiment.errors import SentimentError
from src.agents.market_sentiment.models import MarketSentimentResult
from src.agents.market_sentiment.regime import (
    classify_evidence,
    classify_regime,
    explain,
    result_warnings,
)
from src.market_data.session import require_aware


def require_as_of(as_of):
    """Convert a timezone-aware timestamp to Asia/Kolkata."""
    if not isinstance(as_of, datetime) or as_of.tzinfo is None:
        raise SentimentError(
            "as_of must be timezone-aware. The computer's local zone is not used."
        )
    return require_aware(as_of, "as_of")


class MarketSentimentAgent:
    """Assess the NSE environment from completed candles visible at as_of."""

    def __init__(self, config=None):
        self.config = config if config is not None else SentimentConfig()

    def assess(self, instruments, bars, as_of, benchmark_bars=(), *, previous_closes=None):
        """Return a MarketSentimentResult. This is not a trade signal."""
        as_of_ist = require_as_of(as_of)
        config = self.config
        visible, dropped = index_visible_bars(
            tuple(bars) + tuple(benchmark_bars),
            as_of_ist,
        )
        benchmark_snapshot = build_snapshot(
            config.benchmark_symbol,
            visible.get(config.benchmark_symbol, {}),
            as_of_ist,
            config,
            dropped.get(config.benchmark_symbol, ()),
            previous_closes=previous_closes,
        )
        benchmark = assess_benchmark(benchmark_snapshot)
        universe = select_fno_universe(instruments, config.benchmark_symbol)
        breadth = assess_breadth(
            universe,
            visible,
            dropped,
            as_of_ist,
            config,
            previous_closes=previous_closes,
        )
        regime, rule = classify_regime(benchmark, breadth, config)
        evidence = classify_evidence(benchmark, breadth, regime, config)
        return MarketSentimentResult(
            as_of=as_of_ist,
            benchmark=benchmark,
            breadth=breadth,
            regime=regime,
            evidence_quality=evidence,
            rule=rule,
            warnings=result_warnings(benchmark, breadth),
            rationale=explain(benchmark, breadth, regime, rule, config),
        )
