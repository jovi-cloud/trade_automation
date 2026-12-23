"""Isolated timing-guard logic for M12.4-D Step B pre-block check.

Mirrors the runbook predicate only — does not touch Windows Firewall,
Task Scheduler, DNS, Kite, or live smoke. See M12_4_D_LIVE_RECONNECT_DRILL_RUNBOOK.md
section Step B (B2b).
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta


# Runbook constants (Step B)
BLOCK_SECONDS = 10
MIN_FAILSAFE_REMAINING_SECONDS = 30
FAILSAFE_SECONDS = 60
SCHEDULE_TOLERANCE_SECONDS = 15


def failsafe_remaining_seconds(now: datetime, next_run_time: datetime | None) -> float | None:
    """Seconds until NextRunTime; None if NextRunTime is missing."""
    if next_run_time is None:
        return None
    return (next_run_time - now).total_seconds()


def pre_block_timing_guard_passes(
    now: datetime,
    next_run_time: datetime | None,
    *,
    min_remaining_seconds: float = MIN_FAILSAFE_REMAINING_SECONDS,
) -> bool:
    """True only when NextRunTime is present and far enough in the future."""
    remaining = failsafe_remaining_seconds(now, next_run_time)
    if remaining is None:
        return False
    return remaining >= min_remaining_seconds


def registration_next_run_in_window(
    registered_at: datetime,
    next_run_time: datetime | None,
    *,
    failsafe_seconds: int = FAILSAFE_SECONDS,
    tolerance_seconds: int = SCHEDULE_TOLERANCE_SECONDS,
) -> bool:
    """B2 window check: NextRunTime after registration and within failsafe ± tolerance."""
    if next_run_time is None:
        return False
    if next_run_time <= registered_at:
        return False
    earliest = registered_at + timedelta(seconds=failsafe_seconds - tolerance_seconds)
    latest = registered_at + timedelta(seconds=failsafe_seconds + tolerance_seconds)
    return earliest <= next_run_time <= latest


class TestM124DStepBTimingGuard(unittest.TestCase):
    def test_pre_block_guard_requires_at_least_30s_remaining(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, 0)
        self.assertTrue(pre_block_timing_guard_passes(now, now + timedelta(seconds=30)))
        self.assertFalse(pre_block_timing_guard_passes(now, now + timedelta(seconds=29.9)))

    def test_pre_block_guard_covers_10s_interrupt_plus_margin(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, 0)
        self.assertGreaterEqual(MIN_FAILSAFE_REMAINING_SECONDS, BLOCK_SECONDS)
        self.assertGreaterEqual(MIN_FAILSAFE_REMAINING_SECONDS - BLOCK_SECONDS, 20)
        next_run = now + timedelta(seconds=55)
        self.assertTrue(pre_block_timing_guard_passes(now, next_run))

    def test_pre_block_guard_fails_when_next_run_missing_or_past(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, 0)
        self.assertFalse(pre_block_timing_guard_passes(now, None))
        self.assertFalse(pre_block_timing_guard_passes(now, now))
        self.assertFalse(pre_block_timing_guard_passes(now, now - timedelta(seconds=1)))

    def test_pre_block_guard_fails_if_failsafe_would_fire_during_or_just_after_block(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, 0)
        self.assertFalse(pre_block_timing_guard_passes(now, now + timedelta(seconds=BLOCK_SECONDS)))
        self.assertFalse(pre_block_timing_guard_passes(now, now + timedelta(seconds=20)))

    def test_b2_registration_window_accepts_nominal_60s_trigger(self) -> None:
        registered_at = datetime(2026, 12, 16, 10, 0, 0)
        next_run = registered_at + timedelta(seconds=FAILSAFE_SECONDS)
        self.assertTrue(registration_next_run_in_window(registered_at, next_run))

    def test_b2_registration_window_rejects_stale_or_too_far(self) -> None:
        registered_at = datetime(2026, 12, 16, 10, 0, 0)
        self.assertFalse(registration_next_run_in_window(registered_at, None))
        self.assertFalse(registration_next_run_in_window(registered_at, registered_at))
        self.assertFalse(
            registration_next_run_in_window(
                registered_at,
                registered_at + timedelta(seconds=FAILSAFE_SECONDS - SCHEDULE_TOLERANCE_SECONDS - 1),
            )
        )
        self.assertFalse(
            registration_next_run_in_window(
                registered_at,
                registered_at + timedelta(seconds=FAILSAFE_SECONDS + SCHEDULE_TOLERANCE_SECONDS + 1),
            )
        )

    def test_guard_does_not_imply_execution_proof(self) -> None:
        now = datetime(2026, 12, 16, 10, 0, 0)
        next_run = now + timedelta(seconds=50)
        self.assertTrue(pre_block_timing_guard_passes(now, next_run))
        execution_proven = False
        self.assertFalse(execution_proven)


if __name__ == "__main__":
    unittest.main()
