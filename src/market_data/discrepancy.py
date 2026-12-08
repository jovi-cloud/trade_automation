"""Stage L5.4: Historical vs WebSocket Candle Discrepancy Auditing.

Compares NIFTY (and equity) historical candles against corresponding
WebSocket-generated candles before historical precedence overwrites the
WebSocket row. Preserves evidence in bounded in-memory telemetry and optional
append-only JSONL without altering which source is authoritative.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import threading
from typing import Callable

from src.market_data.models import (
    MarketBar,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
)
from src.market_data.quality_validation import CandleQualityValidator
from src.market_data.session import IST, require_aware


DISCREPANCY_MATCH = "MATCH"
DISCREPANCY_MINOR_DIFFERENCE = "MINOR_DIFFERENCE"
DISCREPANCY_MATERIAL_DIFFERENCE = "MATERIAL_DIFFERENCE"
DISCREPANCY_UNCOMPARABLE = "UNCOMPARABLE"
DISCREPANCY_INVALID_SOURCE_DATA = "INVALID_SOURCE_DATA"

VOLUME_COMPARISON_COMPARED = "COMPARED"
VOLUME_COMPARISON_UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class DiscrepancyConfig:
    """Configurable tolerances for Historical vs WebSocket comparison.

    Attributes:
        match_pct_tolerance: Maximum relative OHLC difference (dimensionless
            ratio, e.g. Decimal("0.0001") = 1 bps) treated as MATCH. Defaults to
            Decimal("0") so exact Decimal agreement is required for MATCH.
        minor_pct_threshold: Maximum relative OHLC difference (dimensionless
            ratio, e.g. Decimal("0.001") = 0.1% / 10 bps) classified as
            MINOR_DIFFERENCE; differences above this are MATERIAL_DIFFERENCE.
    """

    match_pct_tolerance: Decimal = Decimal("0")
    minor_pct_threshold: Decimal = Decimal("0.001")

    def __post_init__(self) -> None:
        for name in ("match_pct_tolerance", "minor_pct_threshold"):
            raw = getattr(self, name)
            dec = raw if isinstance(raw, Decimal) else Decimal(str(raw))
            if not dec.is_finite() or dec < 0:
                raise ValueError(f"{name} must be finite and non-negative")
            object.__setattr__(self, name, dec)
        if self.minor_pct_threshold < self.match_pct_tolerance:
            raise ValueError(
                "minor_pct_threshold must be >= match_pct_tolerance"
            )


@dataclass(frozen=True)
class CandleDiscrepancyRecord:
    """Immutable audit record comparing one WebSocket candle and one historical candle."""

    symbol: str
    timeframe: str
    candle_timestamp: datetime
    websocket_ohlc: tuple[Decimal, Decimal, Decimal, Decimal] | None
    historical_ohlc: tuple[Decimal, Decimal, Decimal, Decimal] | None
    open_abs_diff: Decimal | None
    high_abs_diff: Decimal | None
    low_abs_diff: Decimal | None
    close_abs_diff: Decimal | None
    open_pct_diff: Decimal | None
    high_pct_diff: Decimal | None
    low_pct_diff: Decimal | None
    close_pct_diff: Decimal | None
    max_abs_diff: Decimal | None
    max_pct_diff: Decimal | None
    volume_abs_diff: int | None
    volume_pct_diff: Decimal | None
    volume_comparison_status: str
    classification: str
    authoritative_source: str
    comparison_timestamp: datetime
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize to JSON-safe dict preserving Decimal precision as strings."""
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "candle_timestamp": self.candle_timestamp.isoformat(),
            "websocket_ohlc": (
                [str(v) for v in self.websocket_ohlc]
                if self.websocket_ohlc is not None
                else None
            ),
            "historical_ohlc": (
                [str(v) for v in self.historical_ohlc]
                if self.historical_ohlc is not None
                else None
            ),
            "open_abs_diff": str(self.open_abs_diff) if self.open_abs_diff is not None else None,
            "high_abs_diff": str(self.high_abs_diff) if self.high_abs_diff is not None else None,
            "low_abs_diff": str(self.low_abs_diff) if self.low_abs_diff is not None else None,
            "close_abs_diff": str(self.close_abs_diff) if self.close_abs_diff is not None else None,
            "open_pct_diff": str(self.open_pct_diff) if self.open_pct_diff is not None else None,
            "high_pct_diff": str(self.high_pct_diff) if self.high_pct_diff is not None else None,
            "low_pct_diff": str(self.low_pct_diff) if self.low_pct_diff is not None else None,
            "close_pct_diff": str(self.close_pct_diff) if self.close_pct_diff is not None else None,
            "max_abs_diff": str(self.max_abs_diff) if self.max_abs_diff is not None else None,
            "max_pct_diff": str(self.max_pct_diff) if self.max_pct_diff is not None else None,
            "volume_abs_diff": self.volume_abs_diff,
            "volume_pct_diff": str(self.volume_pct_diff) if self.volume_pct_diff is not None else None,
            "volume_comparison_status": self.volume_comparison_status,
            "classification": self.classification,
            "authoritative_source": self.authoritative_source,
            "comparison_timestamp": self.comparison_timestamp.isoformat(),
            "notes": list(self.notes),
        }


class CandleDiscrepancyComparator:
    """Deterministic comparator for WebSocket vs Historical candles."""

    def __init__(
        self,
        *,
        config: DiscrepancyConfig | None = None,
        quality_validator: CandleQualityValidator | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._config = config if config is not None else DiscrepancyConfig()
        self._validator = (
            quality_validator if quality_validator is not None else CandleQualityValidator()
        )
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    @property
    def config(self) -> DiscrepancyConfig:
        return self._config

    def compare(
        self,
        websocket_bar: MarketBar | None,
        historical_bar: MarketBar | None,
        *,
        as_of: datetime | None = None,
        authoritative_source: str = "kite_historical",
    ) -> CandleDiscrepancyRecord:
        """Compare one WebSocket candle against its corresponding historical candle."""
        comparison_ts = require_aware(
            as_of if as_of is not None else self._clock(),
            "as_of",
        ).astimezone(IST)

        if websocket_bar is None or historical_bar is None:
            ref = historical_bar if historical_bar is not None else websocket_bar
            return self._uncomparable_record(
                symbol=ref.symbol if ref is not None else "",
                timeframe=ref.timeframe if ref is not None else "",
                candle_ts=(
                    ref.timestamp.astimezone(IST) if ref is not None else comparison_ts
                ),
                ws_bar=websocket_bar,
                hist_bar=historical_bar,
                comparison_ts=comparison_ts,
                authoritative_source=authoritative_source,
                note="missing candle for comparison",
            )

        ws_ts = require_aware(websocket_bar.timestamp, "websocket_bar.timestamp").astimezone(IST)
        hist_ts = require_aware(historical_bar.timestamp, "historical_bar.timestamp").astimezone(IST)

        if (
            websocket_bar.symbol != historical_bar.symbol
            or websocket_bar.timeframe != historical_bar.timeframe
            or ws_ts != hist_ts
        ):
            return self._uncomparable_record(
                symbol=historical_bar.symbol,
                timeframe=historical_bar.timeframe,
                candle_ts=hist_ts,
                ws_bar=websocket_bar,
                hist_bar=historical_bar,
                comparison_ts=comparison_ts,
                authoritative_source=authoritative_source,
                note=(
                    f"candle identity mismatch: ws=({websocket_bar.symbol},{websocket_bar.timeframe},{ws_ts.isoformat()}) "
                    f"vs hist=({historical_bar.symbol},{historical_bar.timeframe},{hist_ts.isoformat()})"
                ),
            )

        ws_val = self._validator.validate_candle(websocket_bar, as_of=comparison_ts)
        hist_val = self._validator.validate_candle(historical_bar, as_of=comparison_ts)
        notes: list[str] = []
        if not ws_val.is_valid:
            notes.extend(f"ws:{e.code}" for e in ws_val.errors)
        if not hist_val.is_valid:
            notes.extend(f"hist:{e.code}" for e in hist_val.errors)

        ws_ohlc = (
            websocket_bar.open,
            websocket_bar.high,
            websocket_bar.low,
            websocket_bar.close,
        )
        hist_ohlc = (
            historical_bar.open,
            historical_bar.high,
            historical_bar.low,
            historical_bar.close,
        )

        # Volume comparison only when both are AVAILABLE and valid non-negative.
        vol_status = VOLUME_COMPARISON_UNAVAILABLE
        vol_abs_diff: int | None = None
        vol_pct_diff: Decimal | None = None
        if (
            websocket_bar.volume_status == VOLUME_AVAILABLE
            and historical_bar.volume_status == VOLUME_AVAILABLE
            and websocket_bar.volume >= 0
            and historical_bar.volume >= 0
        ):
            vol_status = VOLUME_COMPARISON_COMPARED
            vol_abs_diff = abs(historical_bar.volume - websocket_bar.volume)
            if websocket_bar.volume > 0:
                vol_pct_diff = Decimal(vol_abs_diff) / Decimal(websocket_bar.volume)

        if not ws_val.is_valid or not hist_val.is_valid or any(v <= 0 for v in ws_ohlc):
            return CandleDiscrepancyRecord(
                symbol=historical_bar.symbol,
                timeframe=historical_bar.timeframe,
                candle_timestamp=hist_ts,
                websocket_ohlc=ws_ohlc,
                historical_ohlc=hist_ohlc,
                open_abs_diff=None,
                high_abs_diff=None,
                low_abs_diff=None,
                close_abs_diff=None,
                open_pct_diff=None,
                high_pct_diff=None,
                low_pct_diff=None,
                close_pct_diff=None,
                max_abs_diff=None,
                max_pct_diff=None,
                volume_abs_diff=vol_abs_diff,
                volume_pct_diff=vol_pct_diff,
                volume_comparison_status=vol_status,
                classification=DISCREPANCY_INVALID_SOURCE_DATA,
                authoritative_source=authoritative_source,
                comparison_timestamp=comparison_ts,
                notes=tuple(notes),
            )

        o_abs = abs(historical_bar.open - websocket_bar.open)
        h_abs = abs(historical_bar.high - websocket_bar.high)
        l_abs = abs(historical_bar.low - websocket_bar.low)
        c_abs = abs(historical_bar.close - websocket_bar.close)

        o_pct = o_abs / websocket_bar.open
        h_pct = h_abs / websocket_bar.high
        l_pct = l_abs / websocket_bar.low
        c_pct = c_abs / websocket_bar.close

        max_abs = max(o_abs, h_abs, l_abs, c_abs)
        max_pct = max(o_pct, h_pct, l_pct, c_pct)

        if max_pct <= self._config.match_pct_tolerance:
            classification = DISCREPANCY_MATCH
        elif max_pct <= self._config.minor_pct_threshold:
            classification = DISCREPANCY_MINOR_DIFFERENCE
        else:
            classification = DISCREPANCY_MATERIAL_DIFFERENCE

        return CandleDiscrepancyRecord(
            symbol=historical_bar.symbol,
            timeframe=historical_bar.timeframe,
            candle_timestamp=hist_ts,
            websocket_ohlc=ws_ohlc,
            historical_ohlc=hist_ohlc,
            open_abs_diff=o_abs,
            high_abs_diff=h_abs,
            low_abs_diff=l_abs,
            close_abs_diff=c_abs,
            open_pct_diff=o_pct,
            high_pct_diff=h_pct,
            low_pct_diff=l_pct,
            close_pct_diff=c_pct,
            max_abs_diff=max_abs,
            max_pct_diff=max_pct,
            volume_abs_diff=vol_abs_diff,
            volume_pct_diff=vol_pct_diff,
            volume_comparison_status=vol_status,
            classification=classification,
            authoritative_source=authoritative_source,
            comparison_timestamp=comparison_ts,
            notes=tuple(notes),
        )

    @staticmethod
    def _uncomparable_record(
        *,
        symbol: str,
        timeframe: str,
        candle_ts: datetime,
        ws_bar: MarketBar | None,
        hist_bar: MarketBar | None,
        comparison_ts: datetime,
        authoritative_source: str,
        note: str,
    ) -> CandleDiscrepancyRecord:
        return CandleDiscrepancyRecord(
            symbol=symbol,
            timeframe=timeframe,
            candle_timestamp=candle_ts,
            websocket_ohlc=(
                (ws_bar.open, ws_bar.high, ws_bar.low, ws_bar.close)
                if ws_bar is not None
                else None
            ),
            historical_ohlc=(
                (hist_bar.open, hist_bar.high, hist_bar.low, hist_bar.close)
                if hist_bar is not None
                else None
            ),
            open_abs_diff=None,
            high_abs_diff=None,
            low_abs_diff=None,
            close_abs_diff=None,
            open_pct_diff=None,
            high_pct_diff=None,
            low_pct_diff=None,
            close_pct_diff=None,
            max_abs_diff=None,
            max_pct_diff=None,
            volume_abs_diff=None,
            volume_pct_diff=None,
            volume_comparison_status=VOLUME_COMPARISON_UNAVAILABLE,
            classification=DISCREPANCY_UNCOMPARABLE,
            authoritative_source=authoritative_source,
            comparison_timestamp=comparison_ts,
            notes=(note,),
        )


_REDACTED = "[REDACTED]"


def _redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    result = str(text)
    for secret in secrets:
        if secret:
            result = result.replace(secret, _REDACTED)
    return result


class DiscrepancyTelemetryAuditor:
    """Bounded in-memory telemetry & append-only JSONL exporter for discrepancies."""

    def __init__(
        self,
        *,
        comparator: CandleDiscrepancyComparator | None = None,
        max_records: int = 500,
        jsonl_path: str | Path | None = None,
        secrets: tuple[str, ...] = (),
    ) -> None:
        if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 1:
            raise ValueError("max_records must be a positive int")
        self._comparator = (
            comparator if comparator is not None else CandleDiscrepancyComparator()
        )
        self._max_records = max_records
        self._jsonl_path = Path(jsonl_path) if jsonl_path is not None else None
        self._secrets = tuple(s for s in secrets if s)
        self._lock = threading.Lock()
        self._records: deque[CandleDiscrepancyRecord] = deque(maxlen=max_records)
        self._total_recorded = 0
        self._logging_errors = 0
        self._last_logging_error: str | None = None

    def record_upgrade(
        self,
        websocket_bar: MarketBar,
        historical_bar: MarketBar,
        *,
        as_of: datetime | None = None,
    ) -> CandleDiscrepancyRecord:
        """Compare and record a pre-overwrite historical upgrade event."""
        record = self._comparator.compare(
            websocket_bar,
            historical_bar,
            as_of=as_of,
            authoritative_source=historical_bar.source or "kite_historical",
        )
        self.record(record)
        return record

    def record(self, record: CandleDiscrepancyRecord) -> None:
        """Store record in bounded history and append to JSONL if configured."""
        with self._lock:
            self._records.append(record)
            self._total_recorded += 1
            if self._jsonl_path is not None:
                try:
                    self._jsonl_path.parent.mkdir(parents=True, exist_ok=True)
                    payload = json.dumps(record.to_dict(), sort_keys=True)
                    if self._secrets:
                        payload = _redact_text(payload, secrets=self._secrets)
                    with self._jsonl_path.open("a", encoding="utf-8") as fh:
                        fh.write(payload + "\n")
                except Exception as error:
                    self._logging_errors += 1
                    self._last_logging_error = _redact_text(
                        f"{type(error).__name__}: {error}",
                        secrets=self._secrets,
                    )

    def records(self) -> tuple[CandleDiscrepancyRecord, ...]:
        with self._lock:
            return tuple(self._records)

    def summary(self) -> dict[str, object]:
        with self._lock:
            counts: dict[str, int] = {}
            for rec in self._records:
                counts[rec.classification] = counts.get(rec.classification, 0) + 1
            return {
                "total_recorded": self._total_recorded,
                "retained_records": len(self._records),
                "max_records": self._max_records,
                "classifications": counts,
                "logging_errors": self._logging_errors,
                "last_logging_error": self._last_logging_error,
            }
