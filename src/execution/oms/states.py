"""OMS order states and the enforced transition table."""

from __future__ import annotations

from typing import Mapping

AUTHORISED = "AUTHORISED"
SUBMITTED = "SUBMITTED"
ACKED = "ACKED"
PARTIAL = "PARTIAL"
FILLED = "FILLED"
PENDING_MODIFY = "PENDING_MODIFY"
PENDING_CANCEL = "PENDING_CANCEL"
CANCELLED = "CANCELLED"
REJECTED = "REJECTED"
EXPIRED = "EXPIRED"
UNCERTAIN = "UNCERTAIN"

ALL_STATES = frozenset(
    {
        AUTHORISED,
        SUBMITTED,
        ACKED,
        PARTIAL,
        FILLED,
        PENDING_MODIFY,
        PENDING_CANCEL,
        CANCELLED,
        REJECTED,
        EXPIRED,
        UNCERTAIN,
    }
)
TERMINAL_STATES = frozenset({FILLED, CANCELLED, REJECTED, EXPIRED})
WORKING_STATES = frozenset({ACKED, PARTIAL, PENDING_MODIFY, PENDING_CANCEL})
# Orders whose broker-side existence or outcome is not yet confirmed.
UNRESOLVED_STATES = frozenset({SUBMITTED, UNCERTAIN})
OPEN_STATES = ALL_STATES - TERMINAL_STATES

_BROKER_OUTCOMES = frozenset({ACKED, PARTIAL, FILLED, REJECTED, CANCELLED, EXPIRED})

TRANSITIONS: Mapping[str, frozenset[str]] = {
    AUTHORISED: frozenset({SUBMITTED, REJECTED, EXPIRED, CANCELLED}),
    SUBMITTED: _BROKER_OUTCOMES | {UNCERTAIN},
    ACKED: frozenset({PARTIAL, FILLED, PENDING_MODIFY, PENDING_CANCEL, CANCELLED, REJECTED, EXPIRED, UNCERTAIN}),
    PARTIAL: frozenset({PARTIAL, FILLED, PENDING_MODIFY, PENDING_CANCEL, CANCELLED, EXPIRED, UNCERTAIN}),
    PENDING_MODIFY: frozenset({ACKED, PARTIAL, FILLED, PENDING_CANCEL, CANCELLED, REJECTED, EXPIRED, UNCERTAIN}),
    PENDING_CANCEL: frozenset({ACKED, PARTIAL, FILLED, CANCELLED, REJECTED, EXPIRED, UNCERTAIN}),
    UNCERTAIN: _BROKER_OUTCOMES | {PENDING_CANCEL},
    FILLED: frozenset(),
    CANCELLED: frozenset(),
    REJECTED: frozenset(),
    EXPIRED: frozenset(),
}


class InvalidTransitionError(RuntimeError):
    def __init__(self, from_state: str, to_state: str) -> None:
        super().__init__(f"invalid_order_transition:{from_state}->{to_state}")
        self.from_state = from_state
        self.to_state = to_state


def is_allowed(from_state: str, to_state: str) -> bool:
    return to_state in TRANSITIONS.get(from_state, frozenset())


def assert_transition(from_state: str, to_state: str) -> None:
    if to_state not in ALL_STATES or not is_allowed(from_state, to_state):
        raise InvalidTransitionError(from_state, to_state)


def assert_fill_progress(*, old_filled: int, new_filled: int, quantity: int) -> None:
    """Filled quantity is monotonic and bounded by order quantity."""
    if new_filled < old_filled:
        raise InvalidTransitionError(f"filled={old_filled}", f"filled={new_filled}")
    if new_filled > quantity:
        raise InvalidTransitionError(f"quantity={quantity}", f"filled={new_filled}")


def state_for_fill(*, filled: int, quantity: int, working_state: str = ACKED) -> str:
    if filled >= quantity:
        return FILLED
    if filled > 0:
        return PARTIAL
    return working_state
