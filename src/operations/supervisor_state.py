"""Atomic supervisor state file (M4.1).

The supervisor writes ``logs/nifty_collector_supervisor_state.json`` on every step so readers
(the desktop UI) can report the real recovery state, collector PID and dependency verdicts
instead of inferring ``COL: RUNNING`` from the supervisor lock.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import time
from typing import Any

SCHEMA = "qorvex.supervisor_state.v1"
DEFAULT_STATE_PATH = Path("logs/nifty_collector_supervisor_state.json")


@dataclass(frozen=True)
class SupervisorStateRecord:
    supervisor_pid: int
    supervisor_state: str
    collector_pid: int | None
    collector_running: bool
    last_fresh_status_at: str | None
    auth_state: str
    auth_detail: str | None
    db_available: bool | None
    restart_attempts: int
    last_reason: str | None
    clock_event: str | None
    updated_at: str
    active_alert_conditions: dict[str, Any] = field(default_factory=dict)
    schema: str = SCHEMA

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, default=str)


def write_state_atomic(path: Path, record: SupervisorStateRecord, *, retries: int = 5) -> bool:
    """Write via temp file + ``os.replace``. Returns False (never raises) if the write fails,
    e.g. a reader briefly holds the target open on Windows; the next step retries."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(record.to_json(), encoding="utf-8")
    except OSError:
        return False
    for attempt in range(retries):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.02 * (attempt + 1))
        except OSError:
            break
    try:
        tmp.unlink(missing_ok=True)
    except OSError:
        pass
    return False


def read_state(path: Path) -> dict[str, Any] | None:
    """Parsed state mapping, or None when absent, unreadable, or of another schema."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        return None
    return payload


def state_age_seconds(payload: dict[str, Any], now: datetime) -> float | None:
    raw = payload.get("updated_at")
    try:
        updated = datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    if updated.tzinfo is None or now.tzinfo is None:
        return None
    return (now - updated).total_seconds()
