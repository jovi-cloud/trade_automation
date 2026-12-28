"""REAL execution gate (R1.1 / R1.4).

REAL broker order placement remains unavailable. This module is the single
status surface for execution_mode / broker_execution. No live-order switch.

R1.4 may enable a session-scoped *read-only* REAL runtime foundation; that does
not flip these gates. Order mutation stays disabled until a later milestone.
"""

from __future__ import annotations

# Hard-coded. Do not flip without a separately approved order-submission milestone.
REAL_EXECUTION_AVAILABLE = False
EXECUTION_MODE = "PAPER"
BROKER_EXECUTION = "disabled"


def execution_mode() -> str:
    return EXECUTION_MODE


def broker_execution_status() -> str:
    return BROKER_EXECUTION


def real_execution_refused_reason() -> str:
    return (
        "real_execution_unavailable: broker_execution=disabled "
        "(R1.4 read-only runtime does not enable order mutation)"
    )


def order_mutation_enabled() -> bool:
    """False until an approved milestone enables live order APIs."""
    return bool(REAL_EXECUTION_AVAILABLE)


# Broker-side emergency cancel-all. Separate from order submission: enabling submission does not enable this,
# and this is never enabled while order mutation is disabled. Do not flip without its own owner approval.
BROKER_CANCEL_ALL_ENABLED = False


def broker_cancel_all_enabled() -> bool:
    return bool(BROKER_CANCEL_ALL_ENABLED) and order_mutation_enabled()


def assert_not_real_broker_adapter(adapter_name: str) -> None:
    """Refuse any adapter that claims to place live Kite orders."""
    forbidden = {"kiteexecutionadapter", "livekiteadapter", "realkiteadapter", "kiteorderadapter"}
    if adapter_name.replace("_", "").lower() in forbidden:
        raise RuntimeError(real_execution_refused_reason())
