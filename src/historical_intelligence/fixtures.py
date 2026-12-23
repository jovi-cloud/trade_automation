"""Deterministic SYNTHETIC_TEST_FIXTURE generator for engineering verification.

Fixtures are deliberately priced around 1,000 index points under the instrument
label SYN-INDEX-FIXTURE so they can never be mistaken for NIFTY history. Volume
is always zero, mirroring the audited CSV's characteristic. Optional defects are
injected only for quality-check tests.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from src.market_data.calendar import NseMarketCalendar

from .models import RawRecord
from .timeutil import load_calendar

# (sessions, drift per bar in points, per-bar noise in points)
_REGIME_PLAN = (
    (8, 0.35, 0.8),    # steady uptrend, low volatility
    (6, 0.0, 0.9),     # range
    (6, 0.0, 3.2),     # high-volatility range
    (8, -0.30, 1.0),   # downtrend
    (6, 0.25, 2.4),    # volatile recovery
)


@dataclass(frozen=True)
class FixtureDefects:
    duplicate_identical: bool = False
    duplicate_conflicting: bool = False
    intraday_gap: bool = False
    short_session: bool = False
    invalid_ohlc: bool = False
    off_session_timestamp: bool = False
    holiday_row: bool = False
    outlier: bool = False
    shuffled_pair: bool = False
    missing_value: bool = False


@dataclass(frozen=True)
class FixtureSpec:
    seed: int = 7
    start: date = date(2026, 3, 2)
    base_price: float = 1000.0
    plan: tuple[tuple[int, float, float], ...] = _REGIME_PLAN
    defects: FixtureDefects = field(default_factory=FixtureDefects)

    def describe(self) -> dict[str, Any]:
        return {"generator": "historical_intelligence.fixtures.generate_fixture", "seed": self.seed,
                "start": self.start.isoformat(), "base_price": self.base_price, "plan": [list(p) for p in self.plan],
                "defects": {k: v for k, v in self.defects.__dict__.items() if v}}


def _fmt(x: float) -> str:
    return f"{x:.2f}"


def generate_fixture(spec: FixtureSpec = FixtureSpec(), calendar: NseMarketCalendar | None = None
                     ) -> list[RawRecord]:
    calendar = calendar or load_calendar()
    rng = random.Random(spec.seed)
    sessions: list[date] = []
    day = spec.start
    total = sum(p[0] for p in spec.plan)
    while len(sessions) < total:
        if calendar.is_trading_day(day) and calendar.get_session(day).session_type == "REGULAR":
            sessions.append(day)
        day += timedelta(days=1)

    rows: list[tuple[str, str, str, str, str, str]] = []
    price = spec.base_price
    idx = 0
    for n_sessions, drift, noise in spec.plan:
        for _ in range(n_sessions):
            d = sessions[idx]
            idx += 1
            for t in calendar.expected_bar_times(d, "5m"):
                o = price
                c = max(1.0, o + drift + rng.gauss(0.0, noise))
                hi = max(o, c) + abs(rng.gauss(0.0, noise * 0.5))
                lo = min(o, c) - abs(rng.gauss(0.0, noise * 0.5))
                rows.append((t.strftime("%Y-%m-%d %H:%M:%S"), _fmt(o), _fmt(hi), _fmt(lo), _fmt(c), "0"))
                price = c
            price = price + rng.gauss(0.0, noise)  # overnight gap

    df = spec.defects
    if df.outlier:
        ts, o, h, lo, c, v = rows[300]
        rows[300] = (ts, o, _fmt(float(h) + 150.0), lo, c, v)
    if df.invalid_ohlc:
        ts, o, h, lo, c, v = rows[200]
        rows[200] = (ts, o, _fmt(float(lo) - 1.0), lo, c, v)
    if df.missing_value:
        ts, o, h, lo, c, v = rows[250]
        rows[250] = (ts, o, h, lo, "", v)
    if df.short_session:
        start = 75 * 5
        del rows[start + 60:start + 75]            # 6th session ends 15 bars early
    if df.intraday_gap:
        del rows[75 * 3 + 20:75 * 3 + 23]          # three bars missing inside the 4th session
    if df.duplicate_identical:
        rows.insert(101, rows[100])
    if df.duplicate_conflicting:
        ts, o, h, lo, c, v = rows[120]
        rows.insert(121, (ts, o, _fmt(float(h) + 0.5), lo, c, v))
    if df.off_session_timestamp:
        rows.append((sessions[2].strftime("%Y-%m-%d") + " 15:40:00", "1000.00", "1001.00", "999.00", "1000.50", "0"))
    if df.holiday_row:
        sunday = sessions[0] + timedelta(days=(6 - sessions[0].weekday()))
        rows.append((sunday.strftime("%Y-%m-%d") + " 10:00:00", "1000.00", "1001.00", "999.00", "1000.50", "0"))
    if df.shuffled_pair:
        rows[50], rows[51] = rows[51], rows[50]
    return [RawRecord(i + 1, *r) for i, r in enumerate(rows)]
