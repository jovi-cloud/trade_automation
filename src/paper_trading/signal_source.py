"""Strategy-neutral signal-source contract for the L11.1 paper path.

A signal source only PRODUCES ``PaperSignal`` objects. It holds no database connection,
no runner reference and no write capability. ``PostgresPaperRunner`` is the authority for
index-point paper-session admission and operational controls: it validates, gates on feed
health, enforces one open position, the daily trade limit and the EOD cutoff, and is the only
writer of signal decisions, positions and trade events.

This is NOT monetary risk enforcement. Nothing here sizes a position in rupees, and nothing
here validates the L10.2 per-trade or daily monetary limits. All values are NIFTY index points.

Every concrete source in this module is synthetic and test-only, and is labelled as such.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol, runtime_checkable

from src.paper_trading.models import PaperSignal

SYNTHETIC_LABEL = "SYNTHETIC_L11_TEST"
SYNTHETIC_ID_PREFIX = "SYNTH_L11_"


@runtime_checkable
class SignalSource(Protocol):
    """Produces signals for one session. Must not touch the database or the runner."""

    label: str

    def signals_for_session(self, session_date: date) -> tuple[PaperSignal, ...]:
        ...


@dataclass(frozen=True)
class DeterministicTestSignalSource:
    """Replays a fixed, labelled list of signals. Deterministic and synthetic."""

    signals: tuple[PaperSignal, ...]
    label: str = SYNTHETIC_LABEL

    def __post_init__(self) -> None:
        if self.label != SYNTHETIC_LABEL:
            raise ValueError(f"this source is test-only and must be labelled {SYNTHETIC_LABEL!r}")
        for signal in self.signals:
            if not isinstance(signal, PaperSignal):
                raise TypeError("signals must be PaperSignal instances")
            if not signal.signal_id.startswith(SYNTHETIC_ID_PREFIX):
                # The runner persists signal_id as signal_key, so the label travels with the data.
                raise ValueError(f"synthetic signal_id must start with {SYNTHETIC_ID_PREFIX!r}")
        ids = [signal.signal_id for signal in self.signals]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate signal_id in a test signal source")

    def signals_for_session(self, session_date: date) -> tuple[PaperSignal, ...]:
        selected = [signal for signal in self.signals if signal.session_date == session_date]
        return tuple(sorted(selected, key=lambda signal: (signal.signal_time, signal.signal_id)))
