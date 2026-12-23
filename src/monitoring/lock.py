"""Single-instance collector/supervisor lock using Windows process identity."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from src.desk_control.process import (
    PROCESS_ABSENT,
    PROCESS_ALIVE,
    ProcessIdentity,
    WindowsProcessInspector,
    same_instant,
)
from src.monitoring.errors import DuplicateCollectorError


@dataclass(frozen=True)
class LockRecord:
    """Persisted single-instance lock metadata."""

    host: str
    pid: int
    started_at_iso: str
    role: str


class SingleInstanceCollectorLock:
    """Ensures only one active collector supervisor owns the NIFTY feed."""

    def __init__(
        self,
        lock_path: str | Path,
        *,
        role: str = "nifty_collector_supervisor",
        inspector: WindowsProcessInspector | None = None,
    ) -> None:
        self._lock_path = Path(lock_path)
        self._role = role
        self._inspector = inspector or WindowsProcessInspector()
        self._owned_identity: ProcessIdentity | None = None

    def _read_lock(self) -> dict[str, Any] | None:
        if not self._lock_path.exists():
            return None
        try:
            return json.loads(self._lock_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def is_locked_by_other(self) -> bool:
        payload = self._read_lock()
        if not payload:
            return False
        pid = payload.get("pid")
        host = payload.get("host")
        started_raw = payload.get("started_at")
        if not isinstance(pid, int) or not isinstance(host, str) or not isinstance(started_raw, str):
            return False
        if pid == os.getpid() and host == self._inspector.host:
            return False
        observation = self._inspector.observe(host, pid)
        if observation.state == PROCESS_ABSENT:
            return False
        if observation.state == PROCESS_ALIVE and observation.identity is not None:
            try:
                recorded_started = datetime.fromisoformat(started_raw)
            except ValueError:
                return True
            return same_instant(observation.identity.started_at, recorded_started)
        # UNINSPECTABLE on another host or permission denied -> fail closed
        return True

    def acquire(self) -> LockRecord:
        if self.is_locked_by_other():
            raise DuplicateCollectorError(
                f"Active collector lock already held at {self._lock_path}"
            )
        current = self._inspector.current()
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        record = LockRecord(
            host=current.host,
            pid=current.pid,
            started_at_iso=current.started_at.astimezone(timezone.utc).isoformat(),
            role=self._role,
        )
        self._lock_path.write_text(
            json.dumps(
                {
                    "host": record.host,
                    "pid": record.pid,
                    "started_at": record.started_at_iso,
                    "role": record.role,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        self._owned_identity = current
        return record

    def release(self) -> None:
        if self._owned_identity is None:
            return
        payload = self._read_lock()
        if payload and payload.get("pid") == self._owned_identity.pid:
            try:
                self._lock_path.unlink(missing_ok=True)
            except OSError:
                pass
        self._owned_identity = None
