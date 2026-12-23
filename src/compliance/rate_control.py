"""P3 + P5: Centralised, deterministic order-rate control (SEBI / NSE / Zerodha).

Separates:
1. NSE exchange-level calendar-clock-second TOPS accounting (EXCH:<EXCHANGE>).
2. Zerodha broker API rolling 1.0-second request throttling (BROKER_ROLLING_1S).
3. Zerodha broker account-wide 400 requests/minute (BROKER_MIN:ACCOUNT) across
   PLACE, MODIFY, and CANCEL.
4. Zerodha broker account-wide 5,000 orders/day (BROKER_DAY:ACCOUNT, IST date)
   across PLACE requests.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo

from src.compliance.audit_trail import AuditTrailStore

IST = ZoneInfo("Asia/Kolkata")

REQUEST_TYPE_PLACE = "PLACE"
REQUEST_TYPE_MODIFY = "MODIFY"
REQUEST_TYPE_CANCEL = "CANCEL"
_ALL_REQUEST_TYPES = frozenset({REQUEST_TYPE_PLACE, REQUEST_TYPE_MODIFY, REQUEST_TYPE_CANCEL})


class RateLimitError(RuntimeError):
    """Raised when rate-control configuration or state is invalid/uncertain."""


@dataclass(frozen=True)
class RateLimitConfig:
    """Immutable regulatory and broker order-rate configuration."""

    exchange_limits_ops: Mapping[str, int] = field(
        default_factory=lambda: {"NSE": 10, "NFO": 10, "BSE": 10, "BFO": 10}
    )
    broker_limit_ops: int = 5
    broker_limit_opm: int = 400
    broker_limit_daily: int = 5000
    rolling_window_seconds: float = 1.0

    def __post_init__(self) -> None:
        if not self.exchange_limits_ops:
            raise RateLimitError("exchange_limits_ops_empty")
        for exch, lim in self.exchange_limits_ops.items():
            if not isinstance(exch, str) or not exch.strip():
                raise RateLimitError("invalid_exchange_name")
            if not isinstance(lim, int) or lim <= 0:
                raise RateLimitError(f"invalid_exchange_limit:{exch}:{lim}")
        if not isinstance(self.broker_limit_ops, int) or self.broker_limit_ops <= 0:
            raise RateLimitError(f"invalid_broker_limit_ops:{self.broker_limit_ops}")
        if not isinstance(self.broker_limit_opm, int) or self.broker_limit_opm <= 0:
            raise RateLimitError(f"invalid_broker_limit_opm:{self.broker_limit_opm}")
        if not isinstance(self.broker_limit_daily, int) or self.broker_limit_daily <= 0:
            raise RateLimitError(f"invalid_broker_limit_daily:{self.broker_limit_daily}")
        if self.rolling_window_seconds <= 0:
            raise RateLimitError(f"invalid_rolling_window_seconds:{self.rolling_window_seconds}")

    def effective_limit_for(self, exchange: str) -> tuple[int, int, int]:
        ex = exchange.strip().upper()
        if ex not in self.exchange_limits_ops:
            raise RateLimitError(f"unknown_exchange:{exchange}")
        ex_lim = self.exchange_limits_ops[ex]
        return ex_lim, self.broker_limit_ops, min(ex_lim, self.broker_limit_ops)


@dataclass(frozen=True)
class RateControlDecision:
    allowed: bool
    exchange: str
    calendar_second: int
    request_count: int
    exchange_limit: int
    broker_limit: int
    effective_limit: int
    remaining_capacity: int
    reason: str
    timestamp_iso: str
    correlation_id: str
    request_type: str = REQUEST_TYPE_PLACE
    minute_count: int = 0
    daily_count: int = 0
    rolling_1s_count: int = 0


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS rate_control_counters (
        scope TEXT NOT NULL,
        calendar_second INTEGER NOT NULL,
        count INTEGER NOT NULL,
        PRIMARY KEY (scope, calendar_second)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS rate_control_rolling_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts_epoch REAL NOT NULL
    )
    """,
)


class CentralOrderRateController:
    """Thread-safe, multi-process-capable (SQLite WAL) order-rate limiter."""

    def __init__(
        self,
        config: RateLimitConfig | None = None,
        *,
        db_path: Path | None = None,
        clock_fn: Callable[[], datetime] | None = None,
        audit_store: AuditTrailStore | None = None,
    ) -> None:
        self._config = config or RateLimitConfig()
        self._db_path = Path(db_path) if db_path is not None else None
        self._clock_fn = clock_fn or (lambda: datetime.now(timezone.utc))
        self._audit = audit_store
        self._lock = threading.Lock()
        self._counts: dict[tuple[str, int], int] = {}
        self._rolling_ts: list[float] = []
        self._last_ts_float: float | None = None
        if self._db_path is not None:
            self._init_db()

    @property
    def config(self) -> RateLimitConfig:
        return self._config

    def _connect(self) -> sqlite3.Connection:
        assert self._db_path is not None
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self._db_path, timeout=10.0)

    def _init_db(self) -> None:
        last_err: Exception | None = None
        for attempt in range(10):
            try:
                with closing(self._connect()) as conn, conn:
                    mode_row = conn.execute("PRAGMA journal_mode").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        conn.execute("PRAGMA journal_mode=WAL")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                return
            except sqlite3.OperationalError as exc:
                last_err = exc
                if "locked" not in str(exc).lower() or attempt == 9:
                    raise
                time.sleep(0.05)
        if last_err is not None:
            raise last_err

    def _record_audit(self, dec: RateControlDecision) -> None:
        if self._audit is not None:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="central_order_rate_controller",
                actor="SYSTEM",
                correlation_id=dec.correlation_id,
                payload={
                    "control": "ORDER_RATE_LIMIT",
                    "request_type": dec.request_type,
                    "allowed": dec.allowed,
                    "exchange": dec.exchange,
                    "calendar_second": dec.calendar_second,
                    "request_count": dec.request_count,
                    "rolling_1s_count": dec.rolling_1s_count,
                    "minute_count": dec.minute_count,
                    "daily_count": dec.daily_count,
                    "exchange_limit": dec.exchange_limit,
                    "broker_limit": dec.broker_limit,
                    "effective_limit": dec.effective_limit,
                    "remaining_capacity": dec.remaining_capacity,
                    "reason": dec.reason,
                },
            )

    def _reject(
        self,
        *,
        exchange: str,
        req_type: str,
        cal_sec: int,
        req_count: int,
        ex_lim: int,
        brk_lim: int,
        eff_lim: int,
        reason: str,
        ts_iso: str,
        correlation_id: str,
        min_count: int = 0,
        day_count: int = 0,
        roll_count: int = 0,
    ) -> RateControlDecision:
        dec = RateControlDecision(
            allowed=False,
            exchange=exchange,
            calendar_second=cal_sec,
            request_count=req_count,
            exchange_limit=ex_lim,
            broker_limit=brk_lim,
            effective_limit=eff_lim,
            remaining_capacity=0,
            reason=reason,
            timestamp_iso=ts_iso,
            correlation_id=correlation_id,
            request_type=req_type,
            minute_count=min_count,
            daily_count=day_count,
            rolling_1s_count=roll_count,
        )
        self._record_audit(dec)
        return dec

    def _check_and_inc_persistent_batch(
        self,
        checks: list[tuple[str, int, int, str]],
        *,
        ts_epoch: float,
    ) -> tuple[bool, str, dict[str, int], int]:
        """Atomically check exchange calendar-second, rolling 1s broker, OPM, and daily limits."""
        win = self._config.rolling_window_seconds
        brk_lim = self._config.broker_limit_ops
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            current_vals: dict[str, int] = {}
            for scope, bucket, limit, fail_reason in checks:
                row = conn.execute(
                    "SELECT count FROM rate_control_counters WHERE scope = ? AND calendar_second = ?",
                    (scope, bucket),
                ).fetchone()
                curr = int(row[0]) if row is not None else 0
                current_vals[scope] = curr
                if curr >= limit:
                    return False, f"{fail_reason}:{curr}/{limit}", current_vals, 0

            # Rolling 1.0-second Zerodha broker API check
            conn.execute("DELETE FROM rate_control_rolling_events WHERE ts_epoch < ?", (ts_epoch - 60.0,))
            row_r = conn.execute(
                "SELECT count(*) FROM rate_control_rolling_events WHERE ts_epoch > ?",
                (ts_epoch - win,),
            ).fetchone()
            roll_curr = int(row_r[0]) if row_r is not None else 0
            if roll_curr >= brk_lim:
                return False, f"broker_rolling_1s_limit_exceeded:{roll_curr}/{brk_lim}", current_vals, roll_curr

            for scope, bucket, _limit, _fail_reason in checks:
                new_val = current_vals[scope] + 1
                current_vals[scope] = new_val
                conn.execute(
                    """
                    INSERT INTO rate_control_counters (scope, calendar_second, count)
                    VALUES (?, ?, ?)
                    ON CONFLICT(scope, calendar_second) DO UPDATE SET count = excluded.count
                    """,
                    (scope, bucket, new_val),
                )
            conn.execute("INSERT INTO rate_control_rolling_events (ts_epoch) VALUES (?)", (ts_epoch,))
            return True, "OK", current_vals, roll_curr + 1

    def check_and_consume(
        self,
        *,
        exchange: str,
        correlation_id: str,
        now: datetime | None = None,
        request_type: str = REQUEST_TYPE_PLACE,
    ) -> RateControlDecision:
        """Atomically enforce exchange TOPS, broker rolling-1s, OPM, and daily limits."""
        req_type = str(request_type or "").strip().upper()
        if req_type not in _ALL_REQUEST_TYPES:
            return self._reject(
                exchange=str(exchange),
                req_type=req_type,
                cal_sec=-1,
                req_count=0,
                ex_lim=0,
                brk_lim=self._config.broker_limit_ops,
                eff_lim=0,
                reason=f"invalid_request_type:{request_type}",
                ts_iso="",
                correlation_id=correlation_id,
            )

        try:
            ts = now if now is not None else self._clock_fn()
        except Exception as exc:  # noqa: BLE001
            return self._reject(
                exchange=str(exchange),
                req_type=req_type,
                cal_sec=-1,
                req_count=0,
                ex_lim=0,
                brk_lim=self._config.broker_limit_ops,
                eff_lim=0,
                reason=f"uncertain_clock_state:{type(exc).__name__}",
                ts_iso="",
                correlation_id=correlation_id,
            )

        if not isinstance(ts, datetime) or ts.tzinfo is None or ts.utcoffset() is None:
            return self._reject(
                exchange=str(exchange),
                req_type=req_type,
                cal_sec=-1,
                req_count=0,
                ex_lim=0,
                brk_lim=self._config.broker_limit_ops,
                eff_lim=0,
                reason="uncertain_clock_state:naive_or_invalid_timestamp",
                ts_iso="",
                correlation_id=correlation_id,
            )

        try:
            ex_lim, brk_lim, eff_lim = self._config.effective_limit_for(exchange)
        except RateLimitError as exc:
            return self._reject(
                exchange=str(exchange),
                req_type=req_type,
                cal_sec=int(ts.timestamp()),
                req_count=0,
                ex_lim=0,
                brk_lim=self._config.broker_limit_ops,
                eff_lim=0,
                reason=str(exc),
                ts_iso=ts.isoformat(),
                correlation_id=correlation_id,
            )

        ex_key = exchange.strip().upper()
        ts_epoch = ts.timestamp()
        cal_sec = int(ts_epoch)
        cal_min = cal_sec // 60
        ist_day_int = int(ts.astimezone(IST).strftime("%Y%m%d"))
        ts_iso = ts.isoformat()

        checks: list[tuple[str, int, int, str]] = [
            (f"EXCH:{ex_key}", cal_sec, ex_lim, f"exchange_rate_limit_exceeded:{ex_key}"),
            ("BROKER_MIN:ACCOUNT", cal_min, self._config.broker_limit_opm, "broker_minute_limit_exceeded"),
        ]
        if req_type == REQUEST_TYPE_PLACE:
            checks.append(("BROKER_DAY:ACCOUNT", ist_day_int, self._config.broker_limit_daily, "broker_daily_limit_exceeded"))

        with self._lock:
            if self._last_ts_float is not None and ts_epoch < self._last_ts_float - 1.0:
                return self._reject(
                    exchange=ex_key,
                    req_type=req_type,
                    cal_sec=cal_sec,
                    req_count=0,
                    ex_lim=ex_lim,
                    brk_lim=brk_lim,
                    eff_lim=eff_lim,
                    reason="uncertain_clock_state:clock_moved_backwards",
                    ts_iso=ts_iso,
                    correlation_id=correlation_id,
                )

            if self._db_path is not None:
                try:
                    ok, reason, vals, roll_count = self._check_and_inc_persistent_batch(
                        checks, ts_epoch=ts_epoch
                    )
                except Exception as exc:  # noqa: BLE001
                    return self._reject(
                        exchange=ex_key,
                        req_type=req_type,
                        cal_sec=cal_sec,
                        req_count=0,
                        ex_lim=ex_lim,
                        brk_lim=brk_lim,
                        eff_lim=eff_lim,
                        reason=f"uncertain_rate_state:{type(exc).__name__}",
                        ts_iso=ts_iso,
                        correlation_id=correlation_id,
                    )
                ex_count = vals.get(f"EXCH:{ex_key}", 0)
                min_count = vals.get("BROKER_MIN:ACCOUNT", 0)
                day_count = vals.get("BROKER_DAY:ACCOUNT", 0)
                if not ok:
                    return self._reject(
                        exchange=ex_key,
                        req_type=req_type,
                        cal_sec=cal_sec,
                        req_count=max(ex_count, roll_count),
                        ex_lim=ex_lim,
                        brk_lim=brk_lim,
                        eff_lim=eff_lim,
                        reason=reason,
                        ts_iso=ts_iso,
                        correlation_id=correlation_id,
                        min_count=min_count,
                        day_count=day_count,
                        roll_count=roll_count,
                    )
            else:
                vals_mem: dict[str, int] = {}
                for scope, bucket, limit, fail_reason in checks:
                    curr = self._counts.get((scope, bucket), 0)
                    vals_mem[scope] = curr
                    if curr >= limit:
                        return self._reject(
                            exchange=ex_key,
                            req_type=req_type,
                            cal_sec=cal_sec,
                            req_count=curr,
                            ex_lim=ex_lim,
                            brk_lim=brk_lim,
                            eff_lim=eff_lim,
                            reason=f"{fail_reason}:{curr}/{limit}",
                            ts_iso=ts_iso,
                            correlation_id=correlation_id,
                            min_count=vals_mem.get("BROKER_MIN:ACCOUNT", 0),
                            day_count=vals_mem.get("BROKER_DAY:ACCOUNT", 0),
                        )
                win = self._config.rolling_window_seconds
                self._rolling_ts = [t for t in self._rolling_ts if t > ts_epoch - win]
                if len(self._rolling_ts) >= brk_lim:
                    return self._reject(
                        exchange=ex_key,
                        req_type=req_type,
                        cal_sec=cal_sec,
                        req_count=len(self._rolling_ts),
                        ex_lim=ex_lim,
                        brk_lim=brk_lim,
                        eff_lim=eff_lim,
                        reason=f"broker_rolling_1s_limit_exceeded:{len(self._rolling_ts)}/{brk_lim}",
                        ts_iso=ts_iso,
                        correlation_id=correlation_id,
                        min_count=vals_mem.get("BROKER_MIN:ACCOUNT", 0),
                        day_count=vals_mem.get("BROKER_DAY:ACCOUNT", 0),
                        roll_count=len(self._rolling_ts),
                    )
                for scope, bucket, _limit, _fail_reason in checks:
                    vals_mem[scope] += 1
                    self._counts[(scope, bucket)] = vals_mem[scope]
                self._rolling_ts.append(ts_epoch)
                ex_count = vals_mem[f"EXCH:{ex_key}"]
                min_count = vals_mem["BROKER_MIN:ACCOUNT"]
                day_count = vals_mem.get("BROKER_DAY:ACCOUNT", 0)
                roll_count = len(self._rolling_ts)

            self._last_ts_float = ts_epoch
            curr_count = max(ex_count, roll_count)
            rem = max(0, eff_lim - curr_count)
            dec = RateControlDecision(
                allowed=True,
                exchange=ex_key,
                calendar_second=cal_sec,
                request_count=curr_count,
                exchange_limit=ex_lim,
                broker_limit=brk_lim,
                effective_limit=eff_lim,
                remaining_capacity=rem,
                reason="OK",
                timestamp_iso=ts_iso,
                correlation_id=correlation_id,
                request_type=req_type,
                minute_count=min_count,
                daily_count=day_count,
                rolling_1s_count=roll_count,
            )
            self._record_audit(dec)
            return dec
