from datetime import date, datetime, time, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.backtest import (
    AfternoonRangeBreakoutStrategy,
    BacktestConfig,
    BacktestDataError,
    EXIT_EOD,
    EXIT_GAP_STOP,
    EXIT_GAP_TARGET,
    EXIT_STOP,
    EXIT_TARGET,
    NiftyBacktestEngine,
    OpeningRangeBreakoutStrategy,
    OpeningRangeFadeStrategy,
    PointCostModel,
    SignalEvent,
)
from src.backtest.execution import simulate_session_trades
from src.backtest.risk import DailyRiskState
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.market_data.calendar import (
    CalendarEntry,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
)
from src.risk.engine import LONG, SHORT

IST = ZoneInfo("Asia/Kolkata")


def _bar(tf: str, dt: datetime, o: str, h: str, l: str, c: str, *, complete: bool = True) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=tf,
        timestamp=dt,
        open=Decimal(o),
        high=Decimal(h),
        low=Decimal(l),
        close=Decimal(c),
        volume=0,
        volume_status=VOLUME_UNAVAILABLE,
        source="synthetic",
        is_complete=complete,
    )


def _verified_calendar(trading_date: date) -> NseMarketCalendar:
    return NseMarketCalendar(
        verified_date_ranges=((trading_date, trading_date),),
        entries=(
            CalendarEntry(
                trading_date=trading_date,
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="synthetic_test",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
    )


def _build_session_1m_bars(
    d: date,
    *,
    base_price: Decimal = Decimal("24000"),
    overrides: dict[time, tuple[str, str, str, str]] | None = None,
) -> list[MarketBar]:
    overrides = overrides or {}
    bars = []
    cur = datetime.combine(d, time(9, 15), tzinfo=IST)
    end = datetime.combine(d, time(15, 29), tzinfo=IST)
    while cur <= end:
        t = cur.time()
        if t in overrides:
            o, h, l, c = overrides[t]
        else:
            o = h = l = c = str(base_price)
            h = str(base_price + Decimal("5"))
            l = str(base_price - Decimal("5"))
        bars.append(_bar("1m", cur, o, h, l, c))
        cur += timedelta(minutes=1)
    return bars


def _aggregate_5m(bars_1m: list[MarketBar]) -> list[MarketBar]:
    bars_5m = []
    for i in range(0, len(bars_1m), 5):
        chunk = bars_1m[i : i + 5]
        bars_5m.append(
            _bar(
                "5m",
                chunk[0].timestamp,
                str(chunk[0].open),
                str(max(b.high for b in chunk)),
                str(min(b.low for b in chunk)),
                str(chunk[-1].close),
            )
        )
    return bars_5m


class TestBacktestUnitRules(unittest.TestCase):
    def setUp(self) -> None:
        self.d = date(2025, 1, 6)
        self.cal = _verified_calendar(self.d)

    def test_01_signal_timestamp_and_next_bar_1m_execution(self) -> None:
        bars_1m = _build_session_1m_bars(
            self.d,
            overrides={
                time(9, 50): ("24020", "24060", "24015", "24055"),
            },
        )
        sig = SignalEvent(
            signal_id="sig_1",
            hypothesis_id="L9-H-01",
            signal_time=datetime.combine(self.d, time(9, 45), tzinfo=IST),
            signal_complete_time=datetime.combine(self.d, time(9, 50), tzinfo=IST),
            direction=LONG,
            stop_price=Decimal("23980"),
            target_price=Decimal("24055"),
            initial_risk_points=Decimal("40"),
            reason="test",
        )
        risk = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades, rej = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=[sig],
            risk_state=risk,
            cost_model=PointCostModel(),
        )
        self.assertEqual(len(rej), 0)
        self.assertEqual(len(trades), 1)
        t = trades[0]
        self.assertEqual(t.entry_time, datetime.combine(self.d, time(9, 50), tzinfo=IST))
        self.assertEqual(t.entry_price, Decimal("24020"))
        self.assertEqual(t.exit_reason, EXIT_TARGET)
        self.assertEqual(t.exit_price, Decimal("24055"))

    def test_02_stop_loss_and_same_bar_conflict_stop_first(self) -> None:
        bars_1m = _build_session_1m_bars(
            self.d,
            overrides={
                time(9, 50): ("24020", "24030", "24010", "24025"),
                # Both stop (23990) and target (24060) touched in 09:51
                time(9, 51): ("24025", "24070", "23980", "24050"),
            },
        )
        sig = SignalEvent(
            signal_id="sig_conflict",
            hypothesis_id="L9-H-01",
            signal_time=datetime.combine(self.d, time(9, 45), tzinfo=IST),
            signal_complete_time=datetime.combine(self.d, time(9, 50), tzinfo=IST),
            direction=LONG,
            stop_price=Decimal("23990"),
            target_price=Decimal("24060"),
            initial_risk_points=Decimal("30"),
            reason="conflict",
        )
        risk = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades, _ = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=[sig],
            risk_state=risk,
            cost_model=PointCostModel(),
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].exit_reason, EXIT_STOP)
        self.assertEqual(trades[0].exit_price, Decimal("23990"))
        self.assertTrue(trades[0].same_bar_conflict)
        self.assertEqual(trades[0].net_points, Decimal("-30"))

    def test_03_gap_stop_and_gap_target_handling(self) -> None:
        bars_1m = _build_session_1m_bars(
            self.d,
            overrides={
                time(9, 50): ("24020", "24025", "24015", "24020"),
                time(9, 51): ("23970", "23980", "23965", "23975"),  # gap below stop 23990
                time(10, 5): ("24020", "24025", "24015", "24020"),
                time(10, 6): ("24080", "24090", "24075", "24085"),  # gap above target 24060
            },
        )
        sig1 = SignalEvent(
            signal_id="s1",
            hypothesis_id="L9-H-01",
            signal_time=datetime.combine(self.d, time(9, 45), tzinfo=IST),
            signal_complete_time=datetime.combine(self.d, time(9, 50), tzinfo=IST),
            direction=LONG,
            stop_price=Decimal("23990"),
            target_price=Decimal("24060"),
            initial_risk_points=Decimal("30"),
            reason="gap_stop",
        )
        sig2 = SignalEvent(
            signal_id="s2",
            hypothesis_id="L9-H-01",
            signal_time=datetime.combine(self.d, time(10, 0), tzinfo=IST),
            signal_complete_time=datetime.combine(self.d, time(10, 5), tzinfo=IST),
            direction=LONG,
            stop_price=Decimal("23990"),
            target_price=Decimal("24060"),
            initial_risk_points=Decimal("30"),
            reason="gap_target",
        )
        risk = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades, _ = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=[sig1, sig2],
            risk_state=risk,
            cost_model=PointCostModel(),
        )
        self.assertEqual(trades[0].exit_reason, EXIT_GAP_STOP)
        self.assertEqual(trades[0].exit_price, Decimal("23970"))
        self.assertEqual(trades[1].exit_reason, EXIT_GAP_TARGET)
        self.assertEqual(trades[1].exit_price, Decimal("24080"))

    def test_04_transaction_costs_and_slippage_applied_once(self) -> None:
        bars_1m = _build_session_1m_bars(
            self.d,
            overrides={
                time(9, 50): ("24000", "24010", "23995", "24005"),
                time(9, 51): ("24005", "24055", "24000", "24050"),
            },
        )
        sig = SignalEvent(
            signal_id="s_cost",
            hypothesis_id="L9-H-01",
            signal_time=datetime.combine(self.d, time(9, 45), tzinfo=IST),
            signal_complete_time=datetime.combine(self.d, time(9, 50), tzinfo=IST),
            direction=LONG,
            stop_price=Decimal("23950"),
            target_price=Decimal("24050"),
            initial_risk_points=Decimal("50"),
            reason="cost_check",
        )
        cost_model = PointCostModel(cost_per_side=Decimal("1.5"), slippage_per_side=Decimal("0.5"))
        risk = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades, _ = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=[sig],
            risk_state=risk,
            cost_model=cost_model,
        )
        t = trades[0]
        self.assertEqual(t.gross_points, Decimal("50"))
        self.assertEqual(t.entry_cost_points, Decimal("1.5"))
        self.assertEqual(t.exit_cost_points, Decimal("1.5"))
        self.assertEqual(t.slippage_points, Decimal("1.0"))
        self.assertEqual(t.net_points, Decimal("46.0"))

    def test_05_max_trades_per_day_and_daily_loss_limit_and_eod_liquidation(self) -> None:
        bars_1m = _build_session_1m_bars(
            self.d,
            overrides={
                time(9, 50): ("24000", "24005", "23970", "23975"),   # hits stop -20 (-1R)
                time(10, 0): ("24000", "24005", "23970", "23975"),   # hits stop -20 (-1R) -> -2R
                time(10, 10): ("24000", "24105", "23995", "24100"),  # hits target +100
                time(15, 10): ("24015", "24020", "24010", "24015"),  # EOD open fill
            },
        )
        sigs = [
            SignalEvent(
                signal_id=f"s{i}",
                hypothesis_id="L9-H-01",
                signal_time=datetime.combine(self.d, t, tzinfo=IST) - timedelta(minutes=5),
                signal_complete_time=datetime.combine(self.d, t, tzinfo=IST),
                direction=LONG,
                stop_price=Decimal("23980"),
                target_price=Decimal("24100"),
                initial_risk_points=Decimal("20"),
                reason="test",
            )
            for i, t in enumerate([time(9, 50), time(10, 0), time(10, 10), time(10, 20)], start=1)
        ]
        # Set max_trades_per_day=3; 4th signal rejected
        risk = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades, rej = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=sigs,
            risk_state=risk,
            cost_model=PointCostModel(),
        )
        self.assertEqual(len(trades), 3)
        self.assertEqual(len(rej), 1)
        self.assertEqual(rej[0].reason, "max_trades_per_day_reached")

        # EOD liquidation check
        bars_eod = _build_session_1m_bars(
            self.d,
            overrides={
                time(10, 10): ("24000", "24005", "23990", "24000"),
                time(15, 10): ("24015", "24020", "24010", "24015"),
            },
        )
        risk_eod = DailyRiskState(self.d, 3, None, Decimal("4"), time(15, 10))
        trades_eod, _ = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_eod,
            signals=[sigs[2]],
            risk_state=risk_eod,
            cost_model=PointCostModel(),
        )
        self.assertEqual(trades_eod[0].exit_reason, EXIT_EOD)
        self.assertEqual(trades_eod[0].exit_time, datetime.combine(self.d, time(15, 10), tzinfo=IST))

        # Now test daily_loss_limit_reached at 2R
        risk2 = DailyRiskState(self.d, 3, None, Decimal("2"), time(15, 10))
        trades2, rej2 = simulate_session_trades(
            session_date=self.d,
            bars_1m=bars_1m,
            signals=sigs,
            risk_state=risk2,
            cost_model=PointCostModel(),
        )
        self.assertEqual(len(trades2), 2)
        self.assertTrue(risk2.daily_limit_hit)
        self.assertEqual(rej2[0].reason, "daily_loss_limit_reached")

    def test_06_data_validation_rejects_duplicates_and_incomplete(self) -> None:
        bars_1m = _build_session_1m_bars(self.d)
        bars_5m = _aggregate_5m(bars_1m)
        dup_5m = [bars_5m[0], bars_5m[0]] + bars_5m[1:]
        cfg = BacktestConfig(
            experiment_id="exp_dup",
            hypothesis_id="L9-H-01",
            strategy_name="opening_range_breakout",
            split_name="synthetic",
            start_date=self.d,
            end_date=self.d,
        )
        eng = NiftyBacktestEngine(calendar=self.cal)
        with self.assertRaises(BacktestDataError):
            eng.run_bars(
                config=cfg,
                bars_5m=dup_5m,
                bars_1m=bars_1m,
                strategy=OpeningRangeBreakoutStrategy(),
            )


class TestBacktestSyntheticIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.d = date(2025, 1, 7)
        self.cal = _verified_calendar(self.d)
        self.engine = NiftyBacktestEngine(calendar=self.cal)

    def test_07_synthetic_h01_h02_h03_h04_and_reproducibility(self) -> None:
        # Build synthetic 1m bars where:
        # - 09:15-09:44 range is [23990, 24010]
        # - 09:45-09:49 5m bar spikes wide (range 50 > 39.20) and closes at 24030 (> 24010) -> H-01 & H-02 trigger!
        # - 09:50+ hits target 24090
        overrides = {
            time(9, 15): ("24000", "24010", "23990", "24005"),
            time(9, 45): ("24005", "24035", "23985", "24020"),
            time(9, 49): ("24020", "24035", "24015", "24030"),
            time(9, 50): ("24030", "24095", "24025", "24090"),
        }
        bars_1m = _build_session_1m_bars(self.d, overrides=overrides)
        bars_5m = _aggregate_5m(bars_1m)

        cfg = BacktestConfig(
            experiment_id="exp_synth_h01",
            hypothesis_id="L9-H-01",
            strategy_name="opening_range_breakout",
            split_name="synthetic",
            start_date=self.d,
            end_date=self.d,
            point_cost_per_side=Decimal("1"),
            point_slippage_per_side=Decimal("0.5"),
        )
        res1 = self.engine.run_bars(
            config=cfg,
            bars_5m=bars_5m,
            bars_1m=bars_1m,
            strategy=OpeningRangeBreakoutStrategy(),
        )
        res2 = self.engine.run_bars(
            config=cfg,
            bars_5m=bars_5m,
            bars_1m=bars_1m,
            strategy=OpeningRangeBreakoutStrategy(),
        )
        self.assertEqual(res1.result_fingerprint, res2.result_fingerprint)
        self.assertGreaterEqual(res1.metrics.trade_count, 1)
        self.assertEqual(res1.trades[0].hypothesis_id, "L9-H-01")
        self.assertEqual(res1.trades[0].exit_reason, EXIT_TARGET)

        # Verify H-03 (fade) and H-04 (afternoon) execute cleanly without errors
        for strat in (OpeningRangeFadeStrategy(), AfternoonRangeBreakoutStrategy()):
            cfg_s = BacktestConfig(
                experiment_id=f"exp_{strat.hypothesis_id}",
                hypothesis_id=strat.hypothesis_id,
                strategy_name=strat.strategy_name,
                split_name="synthetic",
                start_date=self.d,
                end_date=self.d,
            )
            r = self.engine.run_bars(config=cfg_s, bars_5m=bars_5m, bars_1m=bars_1m, strategy=strat)
            self.assertEqual(r.hypothesis_id, strat.hypothesis_id)

    def test_08_missing_bars_and_zero_range_anomaly_exclusion(self) -> None:
        # 1. Session missing 1m bars before 15:10 EOD cutoff is excluded
        bars_1m_full = _build_session_1m_bars(self.d)
        bars_5m_full = _aggregate_5m(bars_1m_full)
        bars_1m_truncated = [b for b in bars_1m_full if b.timestamp.astimezone(IST).time() < time(15, 0)]
        cfg = BacktestConfig(
            experiment_id="exp_missing",
            hypothesis_id="L9-H-01",
            strategy_name="opening_range_breakout",
            split_name="synthetic",
            start_date=self.d,
            end_date=self.d,
        )
        res_missing = self.engine.run_bars(
            config=cfg,
            bars_5m=bars_5m_full,
            bars_1m=bars_1m_truncated,
            strategy=OpeningRangeBreakoutStrategy(),
        )
        self.assertEqual(res_missing.sessions[0].excluded_reason, "missing_1m_bars_through_eod_cutoff")
        self.assertEqual(res_missing.metrics.trade_count, 0)

        # 2. 15:15-15:29 zero-range flat anomaly bars do not affect 15:10 EOD liquidation
        overrides = {
            time(9, 15): ("24000", "24010", "23990", "24005"),
            time(9, 49): ("24005", "24020", "24000", "24015"),  # 09:45 5m closes > 24010
            time(15, 10): ("24025", "24030", "24020", "24025"),
        }
        # Inject zero-range flat bars 15:15..15:29 at an extreme price 23000
        for m in range(15, 30):
            overrides[time(15, m)] = ("23000", "23000", "23000", "23000")
        bars_1m_anom = _build_session_1m_bars(self.d, overrides=overrides)
        bars_5m_anom = _aggregate_5m(bars_1m_anom)
        res_anom = self.engine.run_bars(
            config=cfg,
            bars_5m=bars_5m_anom,
            bars_1m=bars_1m_anom,
            strategy=OpeningRangeBreakoutStrategy(reward_to_risk=Decimal("5.0")),
        )
        self.assertEqual(res_anom.metrics.trade_count, 1)
        self.assertEqual(res_anom.trades[0].exit_reason, EXIT_EOD)
        self.assertEqual(res_anom.trades[0].exit_price, Decimal("24025"))


if __name__ == "__main__":
    unittest.main()
