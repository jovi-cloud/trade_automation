"""Structured REAL read-only session evidence recorder (R1.7).

Append-only JSONL. Every event carries a mandatory data_source classification.
Never writes secrets. Never invents healthy status.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from src.execution.validation_sources import require_source

_FORBIDDEN_KEYS = frozenset(
    {
        "access_token",
        "api_secret",
        "api_key",
        "request_token",
        "password",
        "token",
        "authorization",
        "secret",
        "credentials",
    }
)

EVENT_SESSION_START = "session_start"
EVENT_SESSION_STOP = "session_stop"
EVENT_HEALTH_OBSERVATION = "health_observation"
EVENT_FEED_STATE = "feed_state_change"
EVENT_COLLECTOR_STATE = "collector_state"
EVENT_BROKER_READ = "broker_read_status"
EVENT_RECONCILIATION = "reconciliation_result"
EVENT_BLOCKING = "blocking_condition"
EVENT_RECOVERY = "recovery_event"
EVENT_UNEXPECTED_TERMINATION = "unexpected_termination"
EVENT_READINESS = "readiness_assessment"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scrub(payload: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in payload.items():
        lower = str(key).lower()
        if lower in _FORBIDDEN_KEYS or any(part in lower for part in ("token", "secret", "password")):
            continue
        if isinstance(value, Mapping):
            out[str(key)] = _scrub(value)
        else:
            out[str(key)] = value
    return out


@dataclass
class SessionEvidenceRecorder:
    """Append-only session evidence log with mandatory source classification."""

    path: Path
    data_source: str
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    _started: bool = field(default=False, init=False, repr=False)
    _event_count: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.data_source = require_source(self.data_source)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def started(self) -> bool:
        return self._started

    @property
    def event_count(self) -> int:
        return self._event_count

    def _append(self, event_type: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
        record = {
            "at": _now_iso(),
            "session_id": self.session_id,
            "event_type": event_type,
            "data_source": self.data_source,
            "payload": _scrub(payload or {}),
        }
        # Integrity: refuse if scrubbing removed everything that looked like secrets
        # but still ensure source is present.
        line = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
        lowered = line.lower()
        for forbidden in ("access_token", "api_secret", "request_token"):
            if forbidden in lowered:
                raise RuntimeError(f"evidence_secret_leak_refused:{forbidden}")
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        self._event_count += 1
        return record

    def start_session(self, **payload: Any) -> dict[str, Any]:
        if self._started:
            raise RuntimeError("session_already_started")
        self._started = True
        return self._append(EVENT_SESSION_START, payload)

    def stop_session(self, **payload: Any) -> dict[str, Any]:
        record = self._append(EVENT_SESSION_STOP, payload)
        self._started = False
        return record

    def record(self, event_type: str, **payload: Any) -> dict[str, Any]:
        if not event_type or not str(event_type).strip():
            raise ValueError("event_type_required")
        return self._append(str(event_type).strip(), payload)

    def record_health(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_HEALTH_OBSERVATION, **payload)

    def record_feed_state(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_FEED_STATE, **payload)

    def record_collector(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_COLLECTOR_STATE, **payload)

    def record_broker_read(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_BROKER_READ, **payload)

    def record_reconciliation(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_RECONCILIATION, **payload)

    def record_blocking(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_BLOCKING, **payload)

    def record_recovery(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_RECOVERY, **payload)

    def record_unexpected_termination(self, **payload: Any) -> dict[str, Any]:
        return self.record(EVENT_UNEXPECTED_TERMINATION, **payload)

    def read_events(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        events: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            events.append(json.loads(line))
        return events

    def verify_integrity(self) -> tuple[bool, str]:
        """Return (ok, detail). Fails if source mix or missing source."""
        events = self.read_events()
        if not events:
            return True, "empty"
        sources = {e.get("data_source") for e in events}
        if None in sources or "" in sources:
            return False, "missing_data_source"
        if len(sources) > 1:
            return False, f"mixed_data_sources:{sorted(sources)}"
        if sources != {self.data_source}:
            return False, f"source_mismatch:expected={self.data_source}"
        for event in events:
            blob = json.dumps(event).lower()
            for forbidden in ("access_token", "api_secret", "request_token"):
                if forbidden in blob:
                    return False, f"secret_key_present:{forbidden}"
            if event.get("session_id") != self.session_id:
                return False, "session_id_mismatch"
        return True, f"events={len(events)} source={self.data_source}"
