"""Repository interface and in-memory implementation for options paper trading.

The PostgreSQL implementation is NOT written or tested here. Its draft schema is
migrations/010_options_paper_trading.sql, which has not been applied anywhere.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


class DuplicateKeyError(Exception):
    """Raised when an idempotency key is written twice with a different payload."""


class OptionsPaperRepository(Protocol):
    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None: ...
    def get_candidate(self, trace_id: str) -> dict[str, Any] | None: ...
    def list_candidates(self) -> list[dict[str, Any]]: ...
    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None: ...
    def get_trade(self, trade_id: str) -> dict[str, Any] | None: ...
    def list_trades(self) -> list[dict[str, Any]]: ...
    def open_trade(self) -> dict[str, Any] | None: ...
    def append_event(self, key: str, record: dict[str, Any]) -> bool: ...
    def list_events(self) -> list[dict[str, Any]]: ...
    def next_trade_number(self) -> int: ...
    def snapshot(self) -> dict[str, Any]: ...
    def restore(self, state: dict[str, Any]) -> None: ...
    def begin_admission(self) -> "AdmissionUnitOfWork": ...


class AdmissionUnitOfWork(Protocol):
    """One transaction for a paper-trade admission.

    Every write made through this object becomes visible together on commit(), or not at all:
    rollback() and any failure before commit() discard them. Reads see the unit's own pending writes.
    """

    def find_trade_by_trace(self, trace_id: str) -> dict[str, Any] | None: ...
    def find_open_trade(self) -> dict[str, Any] | None: ...
    def get_trade(self, trade_id: str) -> dict[str, Any] | None: ...
    def get_candidate(self, trace_id: str) -> dict[str, Any] | None: ...
    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None: ...
    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None: ...
    def append_event(self, key: str, record: dict[str, Any]) -> bool: ...
    def next_trade_number(self) -> int: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


@dataclass
class InMemoryOptionsPaperRepository:
    candidates: dict[str, dict[str, Any]] = field(default_factory=dict)
    trades: dict[str, dict[str, Any]] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    _event_keys: dict[str, dict[str, Any]] = field(default_factory=dict)
    _seq: int = 0
    _trade_no: int = 0

    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self.candidates[trace_id] = copy.deepcopy(record)

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        rec = self.candidates.get(trace_id)
        return copy.deepcopy(rec) if rec is not None else None

    def list_candidates(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(v) for _, v in sorted(self.candidates.items())]

    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self.trades[trade_id] = copy.deepcopy(record)

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        rec = self.trades.get(trade_id)
        return copy.deepcopy(rec) if rec is not None else None

    def list_trades(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(self.trades[k]) for k in sorted(self.trades)]

    def open_trade(self) -> dict[str, Any] | None:
        for rec in self.trades.values():
            if rec["status"] == "OPEN":
                return copy.deepcopy(rec)
        return None

    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        """Append-only. Returns False for an exact replay of an existing key; raises on a conflict."""
        if key in self._event_keys:
            if self._event_keys[key] == record:
                return False
            raise DuplicateKeyError(f"event key {key!r} already recorded with a different payload")
        self._seq += 1
        stored = dict(copy.deepcopy(record), seq=self._seq, key=key)
        self._event_keys[key] = record
        self.events.append(stored)
        return True

    def list_events(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(e) for e in self.events]

    def next_trade_number(self) -> int:
        self._trade_no += 1
        return self._trade_no

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy({
            "candidates": self.candidates,
            "trades": self.trades,
            "events": self.events,
            "event_keys": self._event_keys,
            "seq": self._seq,
            "trade_no": self._trade_no,
        })

    def restore(self, state: dict[str, Any]) -> None:
        self.candidates = copy.deepcopy(state["candidates"])
        self.trades = copy.deepcopy(state["trades"])
        self.events = copy.deepcopy(state["events"])
        self._event_keys = copy.deepcopy(state["event_keys"])
        self._seq = state["seq"]
        self._trade_no = state.get("trade_no", 0)

    def begin_admission(self) -> "InMemoryAdmissionUnitOfWork":
        self._uow_guard()
        return InMemoryAdmissionUnitOfWork(self, guard=self._uow_guard)

    def begin_exit(self) -> "InMemoryAdmissionUnitOfWork":
        """Same unit of work as admission: one staged copy, committed or discarded as a whole."""
        return self.begin_admission()

    def _uow_guard(self) -> None:
        """Hook called before every unit-of-work operation and at commit. No-op here; tests inject failures."""


class InMemoryAdmissionUnitOfWork:
    """Stages writes on a private copy of the repository state.

    commit() swaps the staged state into the target in one assignment. rollback() discards the copy,
    so a failed admission leaves the target, including its trade-number counter, exactly as it was.
    Single-threaded use only: there is no concurrency control in memory.
    """

    def __init__(self, target: InMemoryOptionsPaperRepository, guard: Callable[[], None]) -> None:
        self._target = target
        self._guard = guard
        self._work = InMemoryOptionsPaperRepository()
        self._work.restore(target.snapshot())
        self._open = True

    def _use(self) -> InMemoryOptionsPaperRepository:
        if not self._open:
            raise RuntimeError("admission unit of work is already finished")
        self._guard()
        return self._work

    def find_trade_by_trace(self, trace_id: str) -> dict[str, Any] | None:
        for rec in self._use().trades.values():
            if rec["trace_id"] == trace_id:
                return copy.deepcopy(rec)
        return None

    def find_open_trade(self) -> dict[str, Any] | None:
        return self._use().open_trade()

    def get_trade(self, trade_id: str) -> dict[str, Any] | None:
        return self._use().get_trade(trade_id)

    def get_candidate(self, trace_id: str) -> dict[str, Any] | None:
        return self._use().get_candidate(trace_id)

    def put_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        self._use().put_candidate(trace_id, record)

    def put_trade(self, trade_id: str, record: dict[str, Any]) -> None:
        self._use().put_trade(trade_id, record)

    def append_event(self, key: str, record: dict[str, Any]) -> bool:
        return self._use().append_event(key, record)

    def next_trade_number(self) -> int:
        return self._use().next_trade_number()

    def commit(self) -> None:
        work = self._use()
        self._target.restore(work.snapshot())
        self._open = False

    def rollback(self) -> None:
        self._open = False  # the staged copy is dropped; the target was never modified
