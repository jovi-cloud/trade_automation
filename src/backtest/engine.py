"""Main orchestrator for deterministic L9 NIFTY 50 index backtesting."""

from decimal import Decimal
from typing import Sequence

from src.backtest.costs import PointCostModel
from src.backtest.data_loader import load_aligned_sessions
from src.backtest.execution import simulate_session_trades
from src.backtest.metrics import compute_performance_metrics, compute_result_fingerprint
from src.backtest.models import (
    BacktestConfig,
    BacktestResult,
    SessionResult,
    SignalRejection,
    TradeRecord,
)
from src.backtest.risk import DailyRiskState
from src.backtest.strategies import StrategySignalGenerator
from src.market_data.models import MarketBar
from src.market_data.calendar import NseMarketCalendar
from src.research.models import ResearchDataset


class NiftyBacktestEngine:
    """Deterministic, reproducible NIFTY 50 index backtesting engine."""

    def __init__(self, *, calendar: NseMarketCalendar | None = None) -> None:
        self._calendar = calendar or NseMarketCalendar.from_json_file()

    def run_datasets(
        self,
        *,
        config: BacktestConfig,
        dataset_5m: ResearchDataset,
        dataset_1m: ResearchDataset,
        strategy: StrategySignalGenerator,
    ) -> BacktestResult:
        """Execute a backtest on verified L6 ResearchDataset objects."""
        return self.run_bars(
            config=config,
            bars_5m=dataset_5m.bars,
            bars_1m=dataset_1m.bars,
            strategy=strategy,
            dataset_5m_id=dataset_5m.dataset_id,
            dataset_5m_sha256=dataset_5m.sha256_fingerprint,
            dataset_1m_id=dataset_1m.dataset_id,
            dataset_1m_sha256=dataset_1m.sha256_fingerprint,
        )

    def run_bars(
        self,
        *,
        config: BacktestConfig,
        bars_5m: Sequence[MarketBar],
        bars_1m: Sequence[MarketBar],
        strategy: StrategySignalGenerator,
        dataset_5m_id: str = "synthetic-5m",
        dataset_5m_sha256: str = "synthetic-5m-sha256",
        dataset_1m_id: str = "synthetic-1m",
        dataset_1m_sha256: str = "synthetic-1m-sha256",
    ) -> BacktestResult:
        """Execute a backtest on validated MarketBar sequences."""
        sessions_aligned = load_aligned_sessions(
            bars_5m=bars_5m,
            bars_1m=bars_1m,
            calendar=self._calendar,
            start_date=config.start_date,
            end_date=config.end_date,
            require_complete_sessions=config.require_complete_sessions,
            expected_5m_bars=config.expected_5m_bars_per_session,
            eod_cutoff=config.eod_cutoff,
        )
        cost_model = PointCostModel(
            cost_per_side=config.point_cost_per_side,
            slippage_per_side=config.point_slippage_per_side,
        )

        all_trades: list[TradeRecord] = []
        all_sessions: list[SessionResult] = []
        all_rejections: list[SignalRejection] = []

        for sess in sessions_aligned:
            if sess.excluded_reason is not None:
                all_sessions.append(
                    SessionResult(
                        session_date=sess.session_date,
                        calendar_classification=sess.calendar_classification,
                        trades_taken=0,
                        signals_rejected=0,
                        gross_points=Decimal("0"),
                        net_points=Decimal("0"),
                        net_r=Decimal("0"),
                        daily_limit_hit=False,
                        excluded_reason=sess.excluded_reason,
                    )
                )
                continue

            signals = strategy.generate_session_signals(sess.bars_5m)
            risk_state = DailyRiskState(
                session_date=sess.session_date,
                max_trades_per_day=config.max_trades_per_day,
                max_daily_loss_points=config.max_daily_loss_points,
                max_daily_loss_r=config.max_daily_loss_r,
                eod_cutoff=config.eod_cutoff,
            )
            sess_trades, sess_rej = simulate_session_trades(
                session_date=sess.session_date,
                bars_1m=sess.bars_1m,
                signals=signals,
                risk_state=risk_state,
                cost_model=cost_model,
                conflict_policy=config.same_bar_conflict_policy,
                allow_same_bar_exit_on_entry=config.allow_same_bar_exit_on_entry,
                trade_counter_start=len(all_trades) + 1,
            )
            all_trades.extend(sess_trades)
            all_rejections.extend(sess_rej)
            all_sessions.append(
                SessionResult(
                    session_date=sess.session_date,
                    calendar_classification=sess.calendar_classification,
                    trades_taken=risk_state.trades_taken,
                    signals_rejected=len(sess_rej),
                    gross_points=sum((t.gross_points for t in sess_trades), Decimal("0")),
                    net_points=risk_state.realized_net_points,
                    net_r=risk_state.realized_net_r,
                    daily_limit_hit=risk_state.daily_limit_hit,
                    excluded_reason=None,
                )
            )

        trades_t = tuple(all_trades)
        metrics = compute_performance_metrics(trades=trades_t, sessions=all_sessions)
        cfg_hash = config.config_hash
        fp = compute_result_fingerprint(
            config_hash=cfg_hash,
            dataset_5m_sha256=dataset_5m_sha256,
            dataset_1m_sha256=dataset_1m_sha256,
            trades=trades_t,
        )
        return BacktestResult(
            experiment_id=config.experiment_id,
            hypothesis_id=config.hypothesis_id,
            config_hash=cfg_hash,
            dataset_5m_id=dataset_5m_id,
            dataset_5m_sha256=dataset_5m_sha256,
            dataset_1m_id=dataset_1m_id,
            dataset_1m_sha256=dataset_1m_sha256,
            split_name=config.split_name,
            start_date=config.start_date,
            end_date=config.end_date,
            trades=trades_t,
            sessions=tuple(all_sessions),
            rejections=tuple(all_rejections),
            metrics=metrics,
            result_fingerprint=fp,
        )
