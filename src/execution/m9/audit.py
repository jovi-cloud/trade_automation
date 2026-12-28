"""In-memory M9 lifecycle audit. No production database migration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.execution.m9.contracts import require_aware


@dataclass(frozen=True)
class TransitionRecord:
    event_id: str
    order_id: str
    previous_state: str
    new_state: str
    timestamp: datetime
    trigger: str
    source: str
    validation_result: str
    rejection_reason: str
    correlation_id: str

    def validate(self) -> "TransitionRecord":
        require_aware(self.timestamp, "timestamp")
        if not self.event_id or not self.order_id:
            raise ValueError("audit_identity_required")
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "order_id": self.order_id,
            "previous_state": self.previous_state,
            "new_state": self.new_state,
            "timestamp": self.timestamp.isoformat(),
            "trigger": self.trigger,
            "source": self.source,
            "validation_result": self.validation_result,
            "rejection_reason": self.rejection_reason,
            "correlation_id": self.correlation_id,
        }


class LifecycleAuditLog:
    def __init__(self) -> None:
        self._records: list[TransitionRecord] = []

    def append(self, record: TransitionRecord) -> TransitionRecord:
        record.validate()
        self._records.append(record)
        return record

    def records(self) -> tuple[TransitionRecord, ...]:
        return tuple(self._records)

    def for_order(self, order_id: str) -> tuple[TransitionRecord, ...]:
        return tuple(r for r in self._records if r.order_id == order_id)
