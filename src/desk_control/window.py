"""Scheduled-run clock. Manual historical runs are not limited to this window."""

from datetime import datetime, time

from src.market_data.session import IST, is_weekend, require_aware

WINDOW_START = time(9, 45)
WINDOW_END = time(10, 0)
OUTSIDE_WINDOW = "outside the 09:45-10:00 Asia/Kolkata scheduled window"
NO_DATASET = "no dataset configured"


def trading_date(as_of):
    """Return the Asia/Kolkata calendar date of an aware timestamp."""
    return require_aware(as_of, "as_of").date()


def in_scheduled_window(as_of):
    """True when as_of is a weekday from 09:45 through 10:00 inclusive.

    The clock is Asia/Kolkata. A weekend is outside the window.
    """
    local = require_aware(as_of, "as_of")
    if is_weekend(local.date()):
        return False
    return WINDOW_START <= local.time() <= WINDOW_END


class SystemClock:
    """Current time in Asia/Kolkata. The computer's local zone is not used."""

    def now(self):
        return datetime.now(IST)
