"""Read-only verification that the NIFTY collector is owned by a live supervisor (L10.4.5 B1).

The paper runner never starts a collector. It only checks that the existing supervisor
(``src.monitoring.supervisor_cli`` / ``CollectorRecoverySupervisor``) holds the single-instance lock
and that the lock owner is a live process with the expected identity. The lock file is read but
never created, changed or removed here.

Any unreadable, missing, stale, mismatched or uninspectable lock is refused (fail closed).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from src.desk_control.process import (
    PROCESS_ABSENT,
    PROCESS_ALIVE,
    WindowsProcessInspector,
    same_instant,
)

# Must match the default role of SingleInstanceCollectorLock (src/monitoring/lock.py).
SUPERVISOR_ROLE = "nifty_collector_supervisor"

# Same default path as src/monitoring/supervisor_cli.py (--lock-path).
DEFAULT_COLLECTOR_LOCK_PATH = Path("logs/nifty_collector_supervisor.lock")

REASON_SUPERVISED = "SUPERVISED"
REASON_NO_LOCK = "NO_SUPERVISOR_LOCK"
REASON_LOCK_UNREADABLE = "LOCK_UNREADABLE"
REASON_ROLE_MISMATCH = "LOCK_ROLE_MISMATCH"
REASON_OWNER_NOT_LIVE = "OWNER_NOT_LIVE"
REASON_OWNER_IDENTITY_MISMATCH = "OWNER_IDENTITY_MISMATCH"
REASON_OWNER_UNINSPECTABLE = "OWNER_UNINSPECTABLE"


@dataclass(frozen=True)
class SupervisionVerdict:
    supervised: bool
    reason_code: str
    owner_pid: int | None = None


def _refuse(reason: str, pid: int | None = None) -> SupervisionVerdict:
    return SupervisionVerdict(supervised=False, reason_code=reason, owner_pid=pid)


def verify_supervisor_ownership(
    lock_path: str | Path = DEFAULT_COLLECTOR_LOCK_PATH,
    *,
    inspector: Any | None = None,
) -> SupervisionVerdict:
    """Return whether a live supervisor owns the collector lock. Read-only; never raises."""
    path = Path(lock_path)
    if not path.exists():
        return _refuse(REASON_NO_LOCK)

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _refuse(REASON_LOCK_UNREADABLE)
    if not isinstance(payload, dict):
        return _refuse(REASON_LOCK_UNREADABLE)

    pid = payload.get("pid")
    host = payload.get("host")
    started_raw = payload.get("started_at")
    role = payload.get("role")
    if not (isinstance(pid, int) and isinstance(host, str)
            and isinstance(started_raw, str) and isinstance(role, str)):
        return _refuse(REASON_LOCK_UNREADABLE)

    if role != SUPERVISOR_ROLE:
        return _refuse(REASON_ROLE_MISMATCH, pid)

    try:
        recorded_started = datetime.fromisoformat(started_raw)
    except ValueError:
        return _refuse(REASON_OWNER_IDENTITY_MISMATCH, pid)

    observation = (inspector or WindowsProcessInspector()).observe(host, pid)
    if observation.state == PROCESS_ABSENT:
        return _refuse(REASON_OWNER_NOT_LIVE, pid)
    if observation.state != PROCESS_ALIVE or observation.identity is None:
        return _refuse(REASON_OWNER_UNINSPECTABLE, pid)
    if not same_instant(observation.identity.started_at, recorded_started):
        # The PID has been reused by a different process since the lock was written.
        return _refuse(REASON_OWNER_IDENTITY_MISMATCH, pid)

    return SupervisionVerdict(supervised=True, reason_code=REASON_SUPERVISED, owner_pid=pid)
