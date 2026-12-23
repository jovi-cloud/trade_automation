"""Live NIFTY 50 index intelligence, strategy assessment, and decision history.

Consumes completed 1m and 5m NIFTY bars from PostgreSQL (nifty_market_ops),
normalizes symbol NIFTY -> NIFTY 50 at the analysis boundary, runs the
authoritative options_engine.underlying assessment, and records deduplicated
analysis history into the existing SQLite journal database.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Any, Callable, Sequence
from zoneinfo import ZoneInfo

from src.desk_ops.ops_bars_reader import (
    LiveBarsResult,
    normalize_underlying_bars_for_analysis,
    read_ops_completed_bars,
)
from src.market_data.models import MarketBar
from src.options_engine.underlying import QUALITY_OK, UnderlyingContext, assess_underlying

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class NiftyIntelligenceReport:
    """Complete explainable NIFTY index analysis without fabricated options data."""

    assessed_at: datetime
    available: bool
    source: str
    freshness_1m: str
    freshness_5m: str
    last_1m_at: str
    last_5m_at: str
    last_close: str
    bias: str
    strength: str
    trend: str
    momentum: str
    momentum_pct: str
    volatility_pct: str
    support: str
    resistance: str
    vwap: str
    sentiment: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: tuple[str, ...]
    quality: str
    error: str | None = None


@dataclass(frozen=True)
class AnalysisHistoryEntry:
    """One persisted decision-history record."""

    recorded_at: str
    candle_timestamp: str
    timeframe: str
    source: str
    freshness: str
    last_close: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: str


def _ensure_history_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nifty_analysis_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candle_timestamp TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            source TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            freshness TEXT NOT NULL,
            last_close TEXT NOT NULL,
            bias TEXT NOT NULL,
            trend TEXT NOT NULL,
            momentum TEXT NOT NULL,
            momentum_pct TEXT NOT NULL,
            volatility_pct TEXT NOT NULL,
            support TEXT NOT NULL,
            resistance TEXT NOT NULL,
            vwap TEXT NOT NULL,
            sentiment TEXT NOT NULL,
            strategy_assessment TEXT NOT NULL,
            candidate_status TEXT NOT NULL,
            rejection_reason TEXT NOT NULL,
            warnings_json TEXT NOT NULL,
            UNIQUE(candle_timestamp, timeframe, source)
        )
        """
    )
    conn.commit()


def record_analysis_history(
    journal_path: Path | None,
    report: NiftyIntelligenceReport,
) -> bool:
    """Persist one analysis record if not already recorded for that completed candle.

    Returns True if a new row was inserted, False if deduplicated or skipped.
    """
    if journal_path is None or not report.available:
        return False
    if report.last_5m_at in ("NOT AVAILABLE", "", "NONE"):
        return False
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(journal_path))) as conn:
        _ensure_history_schema(conn)
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO nifty_analysis_history (
                candle_timestamp, timeframe, source, recorded_at, freshness,
                last_close, bias, trend, momentum, momentum_pct, volatility_pct,
                support, resistance, vwap, sentiment, strategy_assessment,
                candidate_status, rejection_reason, warnings_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report.last_5m_at,
                "5m",
                report.source,
                report.assessed_at.isoformat(),
                report.freshness_5m,
                report.last_close,
                report.bias,
                report.trend,
                report.momentum,
                report.momentum_pct,
                report.volatility_pct,
                report.support,
                report.resistance,
                report.vwap,
                report.sentiment,
                report.strategy_assessment,
                report.candidate_status,
                report.rejection_reason,
                json.dumps(list(report.warnings)),
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def list_analysis_history(
    journal_path: Path | None,
    *,
    limit: int = 30,
) -> tuple[AnalysisHistoryEntry, ...]:
    """Read persisted NIFTY analysis history in reverse chronological order."""
    if journal_path is None or not journal_path.exists():
        return ()
    with closing(sqlite3.connect(str(journal_path))) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "nifty_analysis_history" not in tables:
            return ()
        rows = conn.execute(
            """
            SELECT recorded_at, candle_timestamp, timeframe, source, freshness,
                   last_close, bias, trend, momentum, volatility_pct,
                   strategy_assessment, candidate_status, rejection_reason, warnings_json
            FROM nifty_analysis_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
    out: list[AnalysisHistoryEntry] = []
    for r in rows:
        try:
            w_list = json.loads(r[13])
            w_txt = ", ".join(str(x) for x in w_list) if isinstance(w_list, list) else str(r[13])
        except Exception:  # noqa: BLE001
            w_txt = str(r[13])
        out.append(
            AnalysisHistoryEntry(
                recorded_at=str(r[0]),
                candle_timestamp=str(r[1]),
                timeframe=str(r[2]),
                source=str(r[3]),
                freshness=str(r[4]),
                last_close=str(r[5]),
                bias=str(r[6]),
                trend=str(r[7]),
                momentum=str(r[8]),
                volatility_pct=str(r[9]),
                strategy_assessment=str(r[10]),
                candidate_status=str(r[11]),
                rejection_reason=str(r[12]),
                warnings=w_txt or "NONE",
            )
        )
    return tuple(out)


def evaluate_live_nifty_intelligence(
    *,
    bars_1m_result: LiveBarsResult | None = None,
    bars_5m_result: LiveBarsResult | None = None,
    journal_path: Path | None = None,
    now: datetime | None = None,
    connect_fn: Callable[[], Any] | None = None,
    sentiment_regime: str | None = None,
    record_history: bool = True,
) -> NiftyIntelligenceReport:
    """Evaluate live NIFTY 1m/5m completed bars and optionally record decision history."""
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    r1 = bars_1m_result or read_ops_completed_bars(
        timeframe="1m", limit=60, now=now_ist, connect_fn=connect_fn
    )
    r5 = bars_5m_result or read_ops_completed_bars(
        timeframe="5m", limit=60, now=now_ist, connect_fn=connect_fn
    )

    last_1m = r1.last_bar_at.isoformat() if r1.last_bar_at is not None else "NOT AVAILABLE"
    last_5m = r5.last_bar_at.isoformat() if r5.last_bar_at is not None else "NOT AVAILABLE"

    if not r5.bars:
        return NiftyIntelligenceReport(
            assessed_at=now_ist,
            available=False,
            source=r5.source,
            freshness_1m=r1.freshness,
            freshness_5m=r5.freshness,
            last_1m_at=last_1m,
            last_5m_at=last_5m,
            last_close=str(r1.bars[-1].close) if r1.bars else "NOT AVAILABLE",
            bias="NONE",
            strength="0.00",
            trend="UNAVAILABLE",
            momentum="UNAVAILABLE",
            momentum_pct="NOT AVAILABLE",
            volatility_pct="NOT AVAILABLE",
            support="NOT AVAILABLE",
            resistance="NOT AVAILABLE",
            vwap="UNAVAILABLE",
            sentiment="UNAVAILABLE" if sentiment_regime is None else sentiment_regime,
            strategy_assessment="BLOCKED (no completed 5m NIFTY bars)",
            candidate_status="REJECTED",
            rejection_reason=r5.error or "No completed 5m bars available",
            warnings=("5m_bars_unavailable", "nfo_options_unavailable"),
            quality="UNAVAILABLE",
            error=r5.error,
        )

    normalized_5m = normalize_underlying_bars_for_analysis(r5.bars)
    ctx: UnderlyingContext = assess_underlying(
        normalized_5m, sentiment_regime=sentiment_regime
    )

    warnings = list(ctx.warnings)
    if r5.freshness != "FRESH":
        warnings.append(f"5m_bars_{r5.freshness.lower()}")
    if r1.freshness != "FRESH":
        warnings.append(f"1m_bars_{r1.freshness.lower()}")
    warnings.append("nfo_options_unavailable")
    dedup_warnings = tuple(dict.fromkeys(warnings))

    trend = str(ctx.factors.get("trend", "UNAVAILABLE"))
    momentum = str(ctx.factors.get("momentum", "UNAVAILABLE"))

    if ctx.quality != QUALITY_OK:
        strategy_assessment = f"BLOCKED ({ctx.quality}: {', '.join(ctx.reasons)})"
        candidate_status = "REJECTED"
        rejection_reason = ", ".join(ctx.reasons) or "UNDERLYING_NOT_USABLE"
    elif r5.freshness != "FRESH":
        strategy_assessment = f"SETUP_{ctx.bias} (STALE_DATA_HOLD)"
        candidate_status = "REJECTED"
        rejection_reason = f"5m candle data is {r5.freshness}; fresh live bars required for admission"
    else:
        strategy_assessment = f"INDEX_SETUP_{ctx.bias} (strength={ctx.strength})"
        candidate_status = "NO_SUITABLE_CANDIDATE"
        rejection_reason = (
            "NFO options access unavailable — directional index bias computed, "
            "no options contract/premium fabricated"
        )

    report = NiftyIntelligenceReport(
        assessed_at=now_ist,
        available=True,
        source=f"{r5.source} ({r5.bar_source})",
        freshness_1m=r1.freshness,
        freshness_5m=r5.freshness,
        last_1m_at=last_1m,
        last_5m_at=last_5m,
        last_close=str(ctx.last_close) if ctx.last_close is not None else "NOT AVAILABLE",
        bias=ctx.bias,
        strength=str(ctx.strength),
        trend=trend,
        momentum=momentum,
        momentum_pct=str(ctx.momentum_pct) if ctx.momentum_pct is not None else "NOT AVAILABLE",
        volatility_pct=str(ctx.volatility_pct) if ctx.volatility_pct is not None else "NOT AVAILABLE",
        support=str(ctx.support) if ctx.support is not None else "NOT AVAILABLE",
        resistance=str(ctx.resistance) if ctx.resistance is not None else "NOT AVAILABLE",
        vwap=str(ctx.vwap) if ctx.vwap is not None else "UNAVAILABLE",
        sentiment=ctx.sentiment_regime if ctx.sentiment_regime is not None else "UNAVAILABLE",
        strategy_assessment=strategy_assessment,
        candidate_status=candidate_status,
        rejection_reason=rejection_reason,
        warnings=dedup_warnings,
        quality=ctx.quality,
        error=None,
    )
    if record_history:
        record_analysis_history(journal_path, report)
    return report
