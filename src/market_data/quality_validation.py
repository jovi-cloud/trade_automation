"""Stage L5.3: Deterministic Candle Quality Validation for 1m and 5m market data.

Identifies invalid, inconsistent, duplicated, misaligned, overdue-incomplete,
and suspicious candles without modifying, repairing, or persisting market data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable, Iterable, Sequence

from src.market_data.calendar import NseMarketCalendar
from src.market_data.models import (
    TIMEFRAME_5M,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
)
from src.market_data.session import IST, TIMEFRAME_1M, require_aware


SEVERITY_ERROR = "ERROR"
SEVERITY_WARNING = "WARNING"

CATEGORY_OHLC = "OHLC"
CATEGORY_TIMESTAMP = "TIMESTAMP"
CATEGORY_VOLUME = "VOLUME"
CATEGORY_COMPLETENESS = "COMPLETENESS"
CATEGORY_DIAGNOSTIC = "DIAGNOSTIC"

_TIMEFRAME_STEPS = {
    TIMEFRAME_1M: timedelta(minutes=1),
    TIMEFRAME_5M: timedelta(minutes=5),
}


@dataclass(frozen=True)
class QualityIssue:
    """One immutable validation error or diagnostic warning for a candle."""

    code: str
    severity: str
    category: str
    message: str
    symbol: str = ""
    timeframe: str = ""
    timestamp: datetime | None = None


@dataclass(frozen=True)
class CandleQualityConfig:
    """Configurable rules for candle quality validation.

    Suspicious-data thresholds default to None so no arbitrary fixed market
    thresholds are applied unless explicitly configured by the caller.
    """

    supported_timeframes: tuple[str, ...] = (TIMEFRAME_1M, TIMEFRAME_5M)
    max_price_change_pct: Decimal | None = None
    max_range_pct: Decimal | None = None
    max_volume_spike_ratio: Decimal | None = None
    warn_on_unverified_calendar: bool = True

    def __post_init__(self) -> None:
        if not self.supported_timeframes:
            raise ValueError("supported_timeframes must not be empty")
        for tf in self.supported_timeframes:
            if tf not in _TIMEFRAME_STEPS:
                raise ValueError(f"Unsupported timeframe in config: {tf!r}")
        for name in (
            "max_price_change_pct",
            "max_range_pct",
            "max_volume_spike_ratio",
        ):
            val = getattr(self, name)
            if val is not None:
                dec = val if isinstance(val, Decimal) else Decimal(str(val))
                if not dec.is_finite() or dec <= 0:
                    raise ValueError(f"{name} must be positive and finite")
                object.__setattr__(self, name, dec)


@dataclass(frozen=True)
class CandleValidationResult:
    """Immutable validation outcome for a single candle."""

    symbol: str
    timeframe: str
    timestamp: datetime | None
    is_valid: bool
    has_warnings: bool
    is_forming: bool
    is_overdue_incomplete: bool
    errors: tuple[QualityIssue, ...]
    warnings: tuple[QualityIssue, ...]

    @property
    def issues(self) -> tuple[QualityIssue, ...]:
        return self.errors + self.warnings


@dataclass(frozen=True)
class BatchValidationResult:
    """Immutable validation outcome for a batch of candles."""

    total_count: int
    valid_count: int
    invalid_count: int
    warning_candle_count: int
    error_count: int
    warning_count: int
    duplicate_timestamps: tuple[datetime, ...]
    candle_results: tuple[CandleValidationResult, ...]
    errors: tuple[QualityIssue, ...]
    warnings: tuple[QualityIssue, ...]

    @property
    def is_valid(self) -> bool:
        return self.invalid_count == 0 and self.error_count == 0

    def summary_text(self) -> str:
        status = "VALID" if self.is_valid else "INVALID"
        return (
            f"[{status}] total={self.total_count}, valid={self.valid_count}, "
            f"invalid={self.invalid_count}, errors={self.error_count}, "
            f"warnings={self.warning_count}, duplicates={len(self.duplicate_timestamps)}"
        )


def _as_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or isinstance(value, float) or value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        try:
            dec = Decimal(value.strip())
        except InvalidOperation:
            return None
        return dec if dec.is_finite() else None
    return None


class CandleQualityValidator:
    """Deterministic, read-only quality validator for 1m and 5m candles."""

    def __init__(
        self,
        *,
        config: CandleQualityConfig | None = None,
        calendar: NseMarketCalendar | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._config = config if config is not None else CandleQualityConfig()
        self._calendar = calendar
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    @property
    def config(self) -> CandleQualityConfig:
        return self._config

    def validate_candle(
        self,
        candle: object,
        *,
        as_of: datetime | None = None,
        previous_candle: object | None = None,
    ) -> CandleValidationResult:
        """Validate a single candle without mutating or repairing it."""
        as_of_ist = require_aware(
            as_of if as_of is not None else self._clock(),
            "as_of",
        ).astimezone(IST)
        prev_close, prev_vol = self._extract_prev_baseline(previous_candle)
        result, _, _ = self._validate_one(
            candle,
            as_of_ist=as_of_ist,
            seen_keys=None,
            prev_close=prev_close,
            prev_volume=prev_vol,
        )
        return result

    def validate_batch(
        self,
        candles: Iterable[object],
        *,
        as_of: datetime | None = None,
    ) -> BatchValidationResult:
        """Validate a batch of candles, including duplicate and cross-bar checks."""
        as_of_ist = require_aware(
            as_of if as_of is not None else self._clock(),
            "as_of",
        ).astimezone(IST)
        seen_keys: set[tuple[str, str, datetime]] = set()
        duplicate_timestamps: list[datetime] = []
        last_baseline: dict[tuple[str, str], tuple[Decimal | None, int | None]] = {}

        candle_results: list[CandleValidationResult] = []
        all_errors: list[QualityIssue] = []
        all_warnings: list[QualityIssue] = []

        for candle in candles:
            symbol = str(getattr(candle, "symbol", "") or "").strip().upper()
            timeframe = str(getattr(candle, "timeframe", "") or "").strip()
            prev_close, prev_vol = last_baseline.get((symbol, timeframe), (None, None))

            prior_seen_len = len(seen_keys)
            result, close_val, avail_vol = self._validate_one(
                candle,
                as_of_ist=as_of_ist,
                seen_keys=seen_keys,
                prev_close=prev_close,
                prev_volume=prev_vol,
            )
            if (
                len(seen_keys) == prior_seen_len
                and result.timestamp is not None
                and any(e.code == "DUPLICATE_TIMESTAMP" for e in result.errors)
            ):
                duplicate_timestamps.append(result.timestamp)

            candle_results.append(result)
            all_errors.extend(result.errors)
            all_warnings.extend(result.warnings)

            if close_val is not None or avail_vol is not None:
                new_close = close_val if close_val is not None else prev_close
                new_vol = avail_vol if avail_vol is not None else prev_vol
                last_baseline[(symbol, timeframe)] = (new_close, new_vol)

        total = len(candle_results)
        valid_count = sum(1 for r in candle_results if r.is_valid)
        warning_candle_count = sum(1 for r in candle_results if r.has_warnings)
        return BatchValidationResult(
            total_count=total,
            valid_count=valid_count,
            invalid_count=total - valid_count,
            warning_candle_count=warning_candle_count,
            error_count=len(all_errors),
            warning_count=len(all_warnings),
            duplicate_timestamps=tuple(duplicate_timestamps),
            candle_results=tuple(candle_results),
            errors=tuple(all_errors),
            warnings=tuple(all_warnings),
        )

    def _extract_prev_baseline(
        self,
        previous_candle: object | None,
    ) -> tuple[Decimal | None, int | None]:
        if previous_candle is None:
            return None, None
        close_val = _as_decimal(getattr(previous_candle, "close", None))
        if close_val is not None and close_val <= 0:
            close_val = None
        vol_status = str(getattr(previous_candle, "volume_status", "") or "").strip().upper()
        vol_raw = getattr(previous_candle, "volume", None)
        avail_vol = (
            vol_raw
            if vol_status == VOLUME_AVAILABLE
            and isinstance(vol_raw, int)
            and not isinstance(vol_raw, bool)
            and vol_raw >= 0
            else None
        )
        return close_val, avail_vol

    def _validate_one(
        self,
        candle: object,
        *,
        as_of_ist: datetime,
        seen_keys: set[tuple[str, str, datetime]] | None,
        prev_close: Decimal | None,
        prev_volume: int | None,
    ) -> tuple[CandleValidationResult, Decimal | None, int | None]:
        symbol = str(getattr(candle, "symbol", "") or "").strip().upper()
        timeframe = str(getattr(candle, "timeframe", "") or "").strip()
        raw_ts = getattr(candle, "timestamp", None)
        ts_ist: datetime | None = (
            raw_ts.astimezone(IST)
            if isinstance(raw_ts, datetime) and raw_ts.tzinfo is not None
            else None
        )

        errors: list[QualityIssue] = []
        warnings: list[QualityIssue] = []

        def add_error(code: str, category: str, message: str) -> None:
            errors.append(
                QualityIssue(
                    code=code,
                    severity=SEVERITY_ERROR,
                    category=category,
                    message=message,
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp=ts_ist,
                )
            )

        def add_warning(code: str, category: str, message: str) -> None:
            warnings.append(
                QualityIssue(
                    code=code,
                    severity=SEVERITY_WARNING,
                    category=category,
                    message=message,
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp=ts_ist,
                )
            )

        # --- A. OHLC integrity ---
        o_val = _as_decimal(getattr(candle, "open", None))
        h_val = _as_decimal(getattr(candle, "high", None))
        l_val = _as_decimal(getattr(candle, "low", None))
        c_val = _as_decimal(getattr(candle, "close", None))

        ohlc_present = True
        for name, val in (("open", o_val), ("high", h_val), ("low", l_val), ("close", c_val)):
            if val is None:
                ohlc_present = False
                add_error(
                    "INVALID_PRICE",
                    CATEGORY_OHLC,
                    f"{name} is missing or not a finite numeric Decimal",
                )
            elif val <= 0:
                add_error(
                    "NON_POSITIVE_PRICE",
                    CATEGORY_OHLC,
                    f"{name} must be strictly positive (got {val})",
                )

        ohlc_mathematically_valid = False
        if ohlc_present and o_val > 0 and h_val > 0 and l_val > 0 and c_val > 0:
            if h_val < l_val:
                add_error(
                    "HIGH_BELOW_LOW",
                    CATEGORY_OHLC,
                    f"high ({h_val}) is below low ({l_val})",
                )
            if o_val > h_val or o_val < l_val:
                add_error(
                    "OPEN_OUTSIDE_RANGE",
                    CATEGORY_OHLC,
                    f"open ({o_val}) is outside [low={l_val}, high={h_val}]",
                )
            if c_val > h_val or c_val < l_val:
                add_error(
                    "CLOSE_OUTSIDE_RANGE",
                    CATEGORY_OHLC,
                    f"close ({c_val}) is outside [low={l_val}, high={h_val}]",
                )
            ohlc_mathematically_valid = (
                h_val >= l_val and l_val <= o_val <= h_val and l_val <= c_val <= h_val
            )

        # --- B. Timestamp integrity ---
        if not isinstance(raw_ts, datetime):
            add_error("INVALID_TIMESTAMP", CATEGORY_TIMESTAMP, "timestamp is missing or invalid")
        elif raw_ts.tzinfo is None:
            add_error(
                "NAIVE_TIMESTAMP",
                CATEGORY_TIMESTAMP,
                "timestamp must be timezone-aware (Asia/Kolkata)",
            )

        step = _TIMEFRAME_STEPS.get(timeframe)
        if timeframe not in self._config.supported_timeframes or step is None:
            add_error(
                "UNSUPPORTED_TIMEFRAME",
                CATEGORY_TIMESTAMP,
                f"timeframe {timeframe!r} is not supported",
            )

        if ts_ist is not None and step is not None:
            if self._calendar is not None:
                session = self._calendar.get_session(ts_ist.date())
                if not session.is_verified:
                    if self._config.warn_on_unverified_calendar:
                        add_warning(
                            "UNVERIFIED_CALENDAR_DATE",
                            CATEGORY_TIMESTAMP,
                            f"calendar date {ts_ist.date().isoformat()} is unverified",
                        )
                    self._check_basic_alignment(ts_ist, timeframe, add_error)
                elif not session.is_trading_day:
                    add_error(
                        "OUTSIDE_TRADING_SESSION",
                        CATEGORY_TIMESTAMP,
                        f"{ts_ist.isoformat()} falls on non-trading day ({session.session_type})",
                    )
                else:
                    expected_slots = session.expected_bar_times(timeframe)
                    if ts_ist not in expected_slots:
                        if ts_ist.second != 0 or ts_ist.microsecond != 0 or (
                            timeframe == TIMEFRAME_5M
                            and session.open_at is not None
                            and int((ts_ist - session.open_at).total_seconds()) % 300 != 0
                        ):
                            add_error(
                                "MISALIGNED_TIMESTAMP",
                                CATEGORY_TIMESTAMP,
                                f"{ts_ist.isoformat()} is not aligned to {timeframe} boundary",
                            )
                        else:
                            add_error(
                                "OUTSIDE_TRADING_SESSION",
                                CATEGORY_TIMESTAMP,
                                f"{ts_ist.isoformat()} is outside verified session "
                                f"{session.open_at.strftime('%H:%M')}-{session.close_at.strftime('%H:%M')} IST",
                            )
            else:
                self._check_basic_alignment(ts_ist, timeframe, add_error)

            if seen_keys is not None:
                key = (symbol, timeframe, ts_ist)
                if key in seen_keys:
                    add_error(
                        "DUPLICATE_TIMESTAMP",
                        CATEGORY_TIMESTAMP,
                        f"duplicate {timeframe} candle at {ts_ist.isoformat()}",
                    )
                else:
                    seen_keys.add(key)

        # --- C. Volume integrity ---
        vol_status_raw = getattr(candle, "volume_status", None)
        vol_status = str(vol_status_raw).strip().upper() if vol_status_raw is not None else ""
        vol_raw = getattr(candle, "volume", None)

        avail_vol: int | None = None
        if vol_status not in (VOLUME_AVAILABLE, VOLUME_UNAVAILABLE):
            add_error(
                "INVALID_VOLUME_STATUS",
                CATEGORY_VOLUME,
                f"volume_status must be {VOLUME_AVAILABLE} or {VOLUME_UNAVAILABLE}",
            )
        elif vol_status == VOLUME_UNAVAILABLE:
            if vol_raw is None:
                # LiveCandle uses volume=None for unavailable index volume; valid for UNAVAILABLE
                pass
            elif isinstance(vol_raw, bool) or not isinstance(vol_raw, int):
                add_error(
                    "INVALID_VOLUME",
                    CATEGORY_VOLUME,
                    "volume must be integer 0 when volume_status is UNAVAILABLE",
                )
            elif vol_raw < 0:
                add_error(
                    "NEGATIVE_VOLUME",
                    CATEGORY_VOLUME,
                    f"volume must not be negative (got {vol_raw})",
                )
            elif vol_raw != 0:
                add_error(
                    "UNAVAILABLE_VOLUME_NON_ZERO",
                    CATEGORY_VOLUME,
                    f"volume must be 0 when volume_status is UNAVAILABLE (got {vol_raw})",
                )
        else:  # VOLUME_AVAILABLE
            if isinstance(vol_raw, bool) or not isinstance(vol_raw, int):
                add_error(
                    "INVALID_VOLUME",
                    CATEGORY_VOLUME,
                    "volume must be a non-negative integer when volume_status is AVAILABLE",
                )
            elif vol_raw < 0:
                add_error(
                    "NEGATIVE_VOLUME",
                    CATEGORY_VOLUME,
                    f"volume must not be negative (got {vol_raw})",
                )
            else:
                avail_vol = vol_raw

        # --- D. Completeness ---
        is_complete = getattr(candle, "is_complete", None)
        is_forming = False
        is_overdue_incomplete = False
        if not isinstance(is_complete, bool):
            add_error(
                "INVALID_COMPLETENESS_FLAG",
                CATEGORY_COMPLETENESS,
                "is_complete must be a boolean",
            )
        elif not is_complete:
            if ts_ist is not None and step is not None:
                if as_of_ist < (ts_ist + step):
                    is_forming = True
                else:
                    is_overdue_incomplete = True
                    add_error(
                        "OVERDUE_INCOMPLETE_CANDLE",
                        CATEGORY_COMPLETENESS,
                        f"candle at {ts_ist.isoformat()} is incomplete past expected close "
                        f"{(ts_ist + step).isoformat()}",
                    )
            else:
                is_overdue_incomplete = True
                add_error(
                    "OVERDUE_INCOMPLETE_CANDLE",
                    CATEGORY_COMPLETENESS,
                    "candle is incomplete with invalid timestamp or timeframe",
                )

        # --- E. Suspicious data diagnostics (warnings only) ---
        if ohlc_mathematically_valid:
            if self._config.max_range_pct is not None:
                range_pct = (h_val - l_val) / l_val
                if range_pct > self._config.max_range_pct:
                    add_warning(
                        "SUSPICIOUS_OHLC_RANGE",
                        CATEGORY_DIAGNOSTIC,
                        f"OHLC range {range_pct:.4%} exceeds threshold {self._config.max_range_pct:.4%}",
                    )

            if self._config.max_price_change_pct is not None:
                baseline = prev_close if prev_close is not None else o_val
                if baseline is not None and baseline > 0:
                    change_pct = abs(c_val - baseline) / baseline
                    if change_pct > self._config.max_price_change_pct:
                        add_warning(
                            "SUSPICIOUS_PRICE_CHANGE",
                            CATEGORY_DIAGNOSTIC,
                            f"price change {change_pct:.4%} exceeds threshold "
                            f"{self._config.max_price_change_pct:.4%}",
                        )

        if (
            self._config.max_volume_spike_ratio is not None
            and avail_vol is not None
            and prev_volume is not None
            and prev_volume > 0
        ):
            ratio = Decimal(avail_vol) / Decimal(prev_volume)
            if ratio > self._config.max_volume_spike_ratio:
                add_warning(
                    "SUSPICIOUS_VOLUME_CHANGE",
                    CATEGORY_DIAGNOSTIC,
                    f"volume spike ratio {ratio:.2f}x exceeds threshold "
                    f"{self._config.max_volume_spike_ratio:.2f}x",
                )

        result = CandleValidationResult(
            symbol=symbol,
            timeframe=timeframe,
            timestamp=ts_ist,
            is_valid=len(errors) == 0,
            has_warnings=len(warnings) > 0,
            is_forming=is_forming,
            is_overdue_incomplete=is_overdue_incomplete,
            errors=tuple(errors),
            warnings=tuple(warnings),
        )
        valid_close = c_val if ohlc_mathematically_valid else None
        return result, valid_close, avail_vol

    @staticmethod
    def _check_basic_alignment(
        ts_ist: datetime,
        timeframe: str,
        add_error: Callable[[str, str, str], None],
    ) -> None:
        if ts_ist.second != 0 or ts_ist.microsecond != 0:
            add_error(
                "MISALIGNED_TIMESTAMP",
                CATEGORY_TIMESTAMP,
                f"{ts_ist.isoformat()} must have zero seconds and microseconds",
            )
            return
        if timeframe == TIMEFRAME_5M and ts_ist.minute % 5 != 0:
            add_error(
                "MISALIGNED_TIMESTAMP",
                CATEGORY_TIMESTAMP,
                f"{ts_ist.isoformat()} is not aligned to a 5-minute boundary",
            )
