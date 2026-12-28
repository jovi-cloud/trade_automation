"""M9 order state machine.

Pre-submission states live here. Broker-facing states map onto the existing M4
OMS vocabulary so the proven transition table remains authoritative for live
lifecycle mechanics. An acknowledgement is not a fill. An unknown outcome is
neither success nor rejection.
"""

from __future__ import annotations

from typing import Mapping

from src.execution.oms import states as oms_states

CREATED = "CREATED"
VALIDATING = "VALIDATING"
REJECTED = "REJECTED"
READY = "READY"
SUBMISSION_PENDING = "SUBMISSION_PENDING"
ACKNOWLEDGED = "ACKNOWLEDGED"
OPEN = "OPEN"
PARTIALLY_FILLED = "PARTIALLY_FILLED"
FILLED = "FILLED"
CANCEL_PENDING = "CANCEL_PENDING"
CANCELLED = "CANCELLED"
EXPIRED = "EXPIRED"
FAILED = "FAILED"
UNKNOWN = "UNKNOWN"
RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"

M9_STATES = frozenset(
    {
        CREATED,
        VALIDATING,
        REJECTED,
        READY,
        SUBMISSION_PENDING,
        ACKNOWLEDGED,
        OPEN,
        PARTIALLY_FILLED,
        FILLED,
        CANCEL_PENDING,
        CANCELLED,
        EXPIRED,
        FAILED,
        UNKNOWN,
        RECONCILIATION_REQUIRED,
    }
)
TERMINAL_STATES = frozenset({REJECTED, FILLED, CANCELLED, EXPIRED, FAILED})
UNRESOLVED_STATES = frozenset({UNKNOWN, RECONCILIATION_REQUIRED, SUBMISSION_PENDING})

TRANSITIONS: Mapping[str, frozenset[str]] = {
    CREATED: frozenset({VALIDATING, REJECTED, FAILED}),
    VALIDATING: frozenset({READY, REJECTED, FAILED}),
    READY: frozenset({SUBMISSION_PENDING, REJECTED, FAILED, CANCELLED}),
    SUBMISSION_PENDING: frozenset({ACKNOWLEDGED, OPEN, REJECTED, UNKNOWN, FAILED}),
    ACKNOWLEDGED: frozenset({OPEN, PARTIALLY_FILLED, FILLED, CANCEL_PENDING, CANCELLED, REJECTED, EXPIRED, UNKNOWN}),
    OPEN: frozenset({PARTIALLY_FILLED, FILLED, CANCEL_PENDING, CANCELLED, REJECTED, EXPIRED, UNKNOWN}),
    PARTIALLY_FILLED: frozenset({PARTIALLY_FILLED, FILLED, CANCEL_PENDING, CANCELLED, EXPIRED, UNKNOWN}),
    CANCEL_PENDING: frozenset({OPEN, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED, EXPIRED, UNKNOWN}),
    UNKNOWN: frozenset({RECONCILIATION_REQUIRED, ACKNOWLEDGED, OPEN, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED, EXPIRED}),
    RECONCILIATION_REQUIRED: frozenset({ACKNOWLEDGED, OPEN, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED, EXPIRED, UNKNOWN}),
    REJECTED: frozenset(),
    FILLED: frozenset(),
    CANCELLED: frozenset(),
    EXPIRED: frozenset(),
    FAILED: frozenset(),
}

OMS_TO_M9 = {
    oms_states.AUTHORISED: READY,
    oms_states.SUBMITTED: SUBMISSION_PENDING,
    oms_states.ACKED: OPEN,
    oms_states.PARTIAL: PARTIALLY_FILLED,
    oms_states.FILLED: FILLED,
    oms_states.PENDING_MODIFY: OPEN,
    oms_states.PENDING_CANCEL: CANCEL_PENDING,
    oms_states.CANCELLED: CANCELLED,
    oms_states.REJECTED: REJECTED,
    oms_states.EXPIRED: EXPIRED,
    oms_states.UNCERTAIN: UNKNOWN,
}


class InvalidM9TransitionError(RuntimeError):
    def __init__(self, from_state: str, to_state: str) -> None:
        super().__init__(f"invalid_m9_transition:{from_state}->{to_state}")
        self.from_state = from_state
        self.to_state = to_state


def is_allowed(from_state: str, to_state: str) -> bool:
    return to_state in TRANSITIONS.get(from_state, frozenset())


def assert_transition(from_state: str, to_state: str) -> None:
    if from_state not in M9_STATES or to_state not in M9_STATES or not is_allowed(from_state, to_state):
        raise InvalidM9TransitionError(from_state, to_state)


def map_oms_state(oms_state: str, *, acknowledged_pending_open: bool = False) -> str:
    if oms_state == oms_states.ACKED and acknowledged_pending_open:
        return ACKNOWLEDGED
    mapped = OMS_TO_M9.get(oms_state)
    if mapped is None:
        raise InvalidM9TransitionError(str(oms_state), "UNMAPPED")
    return mapped


def acknowledgement_is_not_fill(state: str) -> bool:
    return state in {ACKNOWLEDGED, OPEN, SUBMISSION_PENDING}
