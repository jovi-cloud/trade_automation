"""Deterministic 5-minute strategy signal generators for L9-H-01 through L9-H-04."""

from datetime import timedelta, time
from decimal import Decimal
from typing import Protocol, Sequence

from src.backtest.models import SignalEvent
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.risk.engine import LONG, SHORT


class StrategySignalGenerator(Protocol):
    """Interface for deterministic 5-minute session signal generators."""

    hypothesis_id: str
    strategy_name: str

    def generate_session_signals(self, bars_5m: Sequence[MarketBar]) -> tuple[SignalEvent, ...]:
        """Generate ordered SignalEvents from completed 5-minute bars of one session."""
        ...


class OpeningRangeBreakoutStrategy:
    """L9-H-01: Opening 30-minute (09:15-09:45 IST) Range Breakout."""

    hypothesis_id = "L9-H-01"
    strategy_name = "opening_range_breakout"

    def __init__(
        self,
        *,
        reward_to_risk: Decimal = Decimal("1.5"),
        entry_end_time: time = time(14, 0),
        require_d5_threshold: Decimal | None = None,
        d5_lookback_bars: int = 6,
    ) -> None:
        self.reward_to_risk = reward_to_risk
        self.entry_end_time = entry_end_time
        self.require_d5_threshold = require_d5_threshold
        self.d5_lookback_bars = d5_lookback_bars
        if require_d5_threshold is not None:
            self.hypothesis_id = "L9-H-02"
            self.strategy_name = "volatility_conditioned_breakout"

    def generate_session_signals(self, bars_5m: Sequence[MarketBar]) -> tuple[SignalEvent, ...]:
        open_bars = [
            b for b in bars_5m if time(9, 15) <= b.timestamp.astimezone(IST).time() <= time(9, 40)
        ]
        if len(open_bars) != 6:
            return ()
        or_high = max(b.high for b in open_bars)
        or_low = min(b.low for b in open_bars)
        or_width = or_high - or_low
        if or_width <= 0:
            return ()

        signals: list[SignalEvent] = []
        for idx, b in enumerate(bars_5m):
            ts_ist = b.timestamp.astimezone(IST)
            clock = ts_ist.time()
            if clock < time(9, 45) or clock >= self.entry_end_time:
                continue

            if self.require_d5_threshold is not None:
                lookback = bars_5m[max(0, idx - self.d5_lookback_bars) : idx]
                if not any((lb.high - lb.low) > self.require_d5_threshold for lb in lookback):
                    continue

            if b.close > or_high:
                stop_p = or_low
                risk = b.close - stop_p
                target_p = b.close + (risk * self.reward_to_risk)
                signals.append(
                    SignalEvent(
                        signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}",
                        hypothesis_id=self.hypothesis_id,
                        signal_time=ts_ist,
                        signal_complete_time=ts_ist + timedelta(minutes=5),
                        direction=LONG,
                        stop_price=stop_p,
                        target_price=target_p,
                        initial_risk_points=risk,
                        reason="or_breakout_long",
                    )
                )
            elif b.close < or_low:
                stop_p = or_high
                risk = stop_p - b.close
                target_p = b.close - (risk * self.reward_to_risk)
                signals.append(
                    SignalEvent(
                        signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}",
                        hypothesis_id=self.hypothesis_id,
                        signal_time=ts_ist,
                        signal_complete_time=ts_ist + timedelta(minutes=5),
                        direction=SHORT,
                        stop_price=stop_p,
                        target_price=target_p,
                        initial_risk_points=risk,
                        reason="or_breakout_short",
                    )
                )

        return tuple(signals)


class OpeningRangeFadeStrategy:
    """L9-H-03: Opening 30m Failed-Breakout / Mean-Reversion Fade."""

    hypothesis_id = "L9-H-03"
    strategy_name = "opening_range_fade"

    def __init__(self, *, entry_end_time: time = time(13, 30)) -> None:
        self.entry_end_time = entry_end_time

    def generate_session_signals(self, bars_5m: Sequence[MarketBar]) -> tuple[SignalEvent, ...]:
        open_bars = [
            b for b in bars_5m if time(9, 15) <= b.timestamp.astimezone(IST).time() <= time(9, 40)
        ]
        if len(open_bars) != 6:
            return ()
        or_high = max(b.high for b in open_bars)
        or_low = min(b.low for b in open_bars)
        or_mid = (or_high + or_low) / Decimal("2")
        if or_high <= or_low:
            return ()

        broke_high = False
        broke_low = False
        signals: list[SignalEvent] = []

        for b in bars_5m:
            ts_ist = b.timestamp.astimezone(IST)
            clock = ts_ist.time()
            if clock < time(9, 45) or clock >= self.entry_end_time:
                continue

            if b.high > or_high:
                broke_high = True
            if b.low < or_low:
                broke_low = True

            if broke_high and b.close < or_high and b.close > or_mid:
                stop_p = b.high
                risk = stop_p - b.close
                if risk > 0:
                    signals.append(
                        SignalEvent(
                            signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}_S",
                            hypothesis_id=self.hypothesis_id,
                            signal_time=ts_ist,
                            signal_complete_time=ts_ist + timedelta(minutes=5),
                            direction=SHORT,
                            stop_price=stop_p,
                            target_price=or_mid,
                            initial_risk_points=risk,
                            reason="or_failed_breakout_short",
                        )
                    )
                    broke_high = False
            elif broke_low and b.close > or_low and b.close < or_mid:
                stop_p = b.low
                risk = b.close - stop_p
                if risk > 0:
                    signals.append(
                        SignalEvent(
                            signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}_L",
                            hypothesis_id=self.hypothesis_id,
                            signal_time=ts_ist,
                            signal_complete_time=ts_ist + timedelta(minutes=5),
                            direction=LONG,
                            stop_price=stop_p,
                            target_price=or_mid,
                            initial_risk_points=risk,
                            reason="or_failed_breakout_long",
                        )
                    )
                    broke_low = False

        return tuple(signals)


class AfternoonRangeBreakoutStrategy:
    """L9-H-04: Mid-Day (10:00-12:30 IST) Compression Range Breakout in Afternoon (12:30-14:45)."""

    hypothesis_id = "L9-H-04"
    strategy_name = "afternoon_range_breakout"

    def __init__(
        self,
        *,
        reward_to_risk: Decimal = Decimal("1.5"),
        entry_end_time: time = time(14, 45),
    ) -> None:
        self.reward_to_risk = reward_to_risk
        self.entry_end_time = entry_end_time

    def generate_session_signals(self, bars_5m: Sequence[MarketBar]) -> tuple[SignalEvent, ...]:
        mid_bars = [
            b for b in bars_5m if time(10, 0) <= b.timestamp.astimezone(IST).time() <= time(12, 25)
        ]
        if len(mid_bars) < 20:
            return ()
        mid_high = max(b.high for b in mid_bars)
        mid_low = min(b.low for b in mid_bars)
        if mid_high <= mid_low:
            return ()

        signals: list[SignalEvent] = []
        for b in bars_5m:
            ts_ist = b.timestamp.astimezone(IST)
            clock = ts_ist.time()
            if clock < time(12, 30) or clock >= self.entry_end_time:
                continue

            if b.close > mid_high:
                stop_p = mid_low
                risk = b.close - stop_p
                target_p = b.close + (risk * self.reward_to_risk)
                signals.append(
                    SignalEvent(
                        signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}",
                        hypothesis_id=self.hypothesis_id,
                        signal_time=ts_ist,
                        signal_complete_time=ts_ist + timedelta(minutes=5),
                        direction=LONG,
                        stop_price=stop_p,
                        target_price=target_p,
                        initial_risk_points=risk,
                        reason="afternoon_breakout_long",
                    )
                )
            elif b.close < mid_low:
                stop_p = mid_high
                risk = stop_p - b.close
                target_p = b.close - (risk * self.reward_to_risk)
                signals.append(
                    SignalEvent(
                        signal_id=f"{self.hypothesis_id}_{ts_ist.strftime('%Y%m%d_%H%M')}",
                        hypothesis_id=self.hypothesis_id,
                        signal_time=ts_ist,
                        signal_complete_time=ts_ist + timedelta(minutes=5),
                        direction=SHORT,
                        stop_price=stop_p,
                        target_price=target_p,
                        initial_risk_points=risk,
                        reason="afternoon_breakout_short",
                    )
                )

        return tuple(signals)
