"""Read-only proxy for vendor Kite clients used outside the OMS.

Every module that constructs a Kite client for data or reconciliation reads wraps it here, so an
order, GTT, mutual-fund, conversion or session-invalidation call (or a low-level HTTP write) fails
at the call site regardless of execution gates.
"""

from __future__ import annotations

from typing import Any

_MUTATING_PREFIXES = (
    "place_",
    "modify_",
    "cancel_",
    "exit_",
    "delete_",
    "convert_",
    "invalidate_",
)
_MUTATING_NAMES = frozenset({"_post", "_put", "_delete", "renew_access_token", "generate_session"})


class ReadOnlyKiteViolation(PermissionError):
    """A mutating broker method was requested through a read-only client."""


def is_mutating_attribute(name: str) -> bool:
    return name in _MUTATING_NAMES or name.startswith(_MUTATING_PREFIXES)


class ReadOnlyKiteClient:
    __slots__ = ("_ro_inner",)

    def __init__(self, inner: Any) -> None:
        if isinstance(inner, ReadOnlyKiteClient):
            inner = object.__getattribute__(inner, "_ro_inner")
        object.__setattr__(self, "_ro_inner", inner)

    def __getattr__(self, name: str) -> Any:
        if is_mutating_attribute(name):
            raise ReadOnlyKiteViolation(f"read_only_kite_client_refuses:{name}")
        return getattr(object.__getattribute__(self, "_ro_inner"), name)

    def __setattr__(self, name: str, value: Any) -> None:
        raise ReadOnlyKiteViolation(f"read_only_kite_client_immutable:{name}")

    def __dir__(self) -> list[str]:
        inner = object.__getattribute__(self, "_ro_inner")
        return sorted(n for n in dir(inner) if not is_mutating_attribute(n))

    def __repr__(self) -> str:
        return f"ReadOnlyKiteClient({type(object.__getattribute__(self, '_ro_inner')).__name__})"


def read_only(kite: Any) -> ReadOnlyKiteClient:
    return ReadOnlyKiteClient(kite)
