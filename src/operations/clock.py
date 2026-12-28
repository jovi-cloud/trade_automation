"""Laptop sleep / resume and wall-clock jump detection (M4.1).

On Windows ``time.monotonic()`` keeps counting across sleep, so the signal for a suspend is a
gap between consecutive supervisor polls far larger than the poll interval. A wall-clock step
(manual change, NTP correction) shows up as wall and monotonic elapsed times disagreeing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import time
from typing import Callable

JUMP_NONE = "NONE"
JUMP_RESUME = "RESUME_AFTER_GAP"
JUMP_WALL_CLOCK = "WALL_CLOCK_STEP"


@dataclass(frozen=True)
class ClockObservation:
    kind: str
    gap_seconds: float
    wall_minus_monotonic_seconds: float

    @property
    def jumped(self) -> bool:
        return self.kind != JUMP_NONE


class ClockJumpDetector:
    def __init__(
        self,
        *,
        expected_interval_seconds: float,
        gap_threshold_seconds: float = 30.0,
        skew_threshold_seconds: float = 30.0,
        monotonic_fn: Callable[[], float] = time.monotonic,
        wall_fn: Callable[[], datetime] | None = None,
    ) -> None:
        if expected_interval_seconds <= 0 or gap_threshold_seconds <= 0 or skew_threshold_seconds <= 0:
            raise ValueError("intervals and thresholds must be positive")
        self._expected = float(expected_interval_seconds)
        self._gap_threshold = float(gap_threshold_seconds)
        self._skew_threshold = float(skew_threshold_seconds)
        self._mono = monotonic_fn
        self._wall = wall_fn or (lambda: datetime.now(timezone.utc))
        self._last: tuple[float, datetime] | None = None

    def observe(self) -> ClockObservation:
        mono, wall = self._mono(), self._wall()
        last, self._last = self._last, (mono, wall)
        if last is None:
            return ClockObservation(JUMP_NONE, 0.0, 0.0)
        mono_gap = mono - last[0]
        wall_gap = (wall - last[1]).total_seconds()
        skew = wall_gap - mono_gap
        if abs(skew) > self._skew_threshold:
            return ClockObservation(JUMP_WALL_CLOCK, max(mono_gap, wall_gap), skew)
        if max(mono_gap, wall_gap) > self._expected + self._gap_threshold:
            return ClockObservation(JUMP_RESUME, max(mono_gap, wall_gap), skew)
        return ClockObservation(JUMP_NONE, mono_gap, skew)
