"""M4.1 supervisor runtime: graceful collector runner, sleep/resume-aware supervisor, atomic lock.

These extend ``src.monitoring.recovery`` / ``src.monitoring.lock`` by subclassing, so the
modules in the collector import closure stay byte-for-byte unchanged. Wired in by
``src.monitoring.supervisor_cli``; a running supervisor only picks them up after an
owner-approved restart.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
from typing import Any, Callable

from src.market_data.session import IST, require_aware
from src.monitoring.errors import DuplicateCollectorError
from src.monitoring.health import SubsystemHealthSnapshot
from src.monitoring.lock import LockRecord, SingleInstanceCollectorLock
from src.monitoring.recovery import (
    RECOVERY_FAILED,
    RECOVERY_WAITING_FOR_AUTH,
    RECOVERY_WAITING_FOR_DB,
    CollectorRecoverySupervisor,
    SubprocessCollectorRunner,
    collector_child_env,
    refuse_real_launch_in_isolated_run,
)
from src.operations.clock import ClockJumpDetector, ClockObservation
from src.operations.process_control import (
    NEW_PROCESS_GROUP_FLAGS,
    KillOnCloseJob,
    StopOutcome,
    graceful_stop,
)
from src.operations.supervisor_state import SupervisorStateRecord, write_state_atomic

COLLECTOR_LAUNCHER_MODULE = "src.operations.collector_launcher"


class GracefulSubprocessCollectorRunner(SubprocessCollectorRunner):
    """Launches the collector through ``collector_launcher`` in its own process group, inside a
    kill-on-close job, and stops it gracefully so candles are flushed and ``final_status`` written."""

    def __init__(
        self,
        *,
        graceful_timeout_seconds: float = 20.0,
        popen: Callable[..., Any] = subprocess.Popen,
        job: KillOnCloseJob | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._graceful_timeout = float(graceful_timeout_seconds)
        self._popen = popen
        self._job = job if job is not None else KillOnCloseJob()
        self.last_stop: StopOutcome | None = None
        self.job_assigned = False

    @property
    def pid(self) -> int | None:
        return None if self._proc is None else int(self._proc.pid)

    def build_command(self) -> list[str]:
        return [
            self._python, "-m", COLLECTOR_LAUNCHER_MODULE,
            "--reconcile",
            "--status-interval-seconds", str(self._status_interval_seconds),
            "--stale-seconds", str(self._stale_seconds),
            "--status-log-path", str(self._status_log_path),
            "--calendar-path", self._calendar_path,
        ]

    def start(self) -> None:
        if self.is_alive():
            return
        refuse_real_launch_in_isolated_run(self._popen)
        self._status_log_path.parent.mkdir(parents=True, exist_ok=True)
        child_env = collector_child_env()
        self._mark_launch()
        self._proc = self._popen(self.build_command(), env=child_env, creationflags=NEW_PROCESS_GROUP_FLAGS)
        self.job_assigned = self._job.assign(self._proc.pid)

    def stop(self) -> None:
        if self._proc is None:
            return
        self.last_stop = graceful_stop(self._proc, graceful_timeout=self._graceful_timeout)
        self._proc = None

    def close(self) -> None:
        self._job.close()


class ResilientCollectorRecoverySupervisor(CollectorRecoverySupervisor):
    """Adds sleep/resume handling, auth-cache invalidation, and the atomic state file."""

    def __init__(
        self,
        *,
        clock: ClockJumpDetector | None = None,
        auth_probe: Any | None = None,
        state_path: Path | None = None,
        resume_grace_seconds: float = 60.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._clock = clock
        self._auth = auth_probe
        self._state_path = None if state_path is None else Path(state_path)
        self._resume_grace = timedelta(seconds=resume_grace_seconds)
        self._resume_grace_until: datetime | None = None
        self._last_clock_event: str | None = None
        self.clock_events: list[ClockObservation] = []

    def _on_clock_jump(self, obs: ClockObservation, now: datetime) -> None:
        self.clock_events.append(obs)
        self._last_clock_event = f"{obs.kind}:{obs.gap_seconds:.0f}s@{now.isoformat()}"
        if self._auth is not None and hasattr(self._auth, "invalidate"):
            self._auth.invalidate()  # the token may have expired at 06:00 IST while asleep
        self._healthy_since = None
        if self._state not in (RECOVERY_FAILED, RECOVERY_WAITING_FOR_AUTH, RECOVERY_WAITING_FOR_DB):
            # Treat resume like a fresh launch for evidence and first-candle grace.
            self._last_restart_at = now
            self._resume_grace_until = now + self._resume_grace

    def step(self, now: datetime | None = None) -> SubsystemHealthSnapshot:
        current = require_aware(now or self._now_fn(), "now").astimezone(IST)
        if self._clock is not None:
            obs = self._clock.observe()
            if obs.jumped:
                self._on_clock_jump(obs, current)
        if (
            self._resume_grace_until is not None
            and current < self._resume_grace_until
            and self._state != RECOVERY_FAILED
            and self._runner.is_alive()
        ):
            snap = self._monitor.assess(collector_summary=self._evidence_summary(), collector_alive=True,
                                        now=current, emit_alerts=False)
            if snap.auth_valid and snap.db_available and not snap.is_operational_healthy:
                # Give the collector's own WebSocket reconnect a bounded chance before restarting.
                self._write_state(snap, current)
                return snap
        if self._resume_grace_until is not None and current >= self._resume_grace_until:
            self._resume_grace_until = None
        snap = super().step(current)
        self._write_state(snap, current)
        return snap

    def _write_state(self, snap: SubsystemHealthSnapshot, now: datetime) -> None:
        if self._state_path is None:
            return
        auth_last = getattr(self._auth, "last_result", None)
        conditions = getattr(self._alerts, "active_conditions", None)
        record = SupervisorStateRecord(
            supervisor_pid=os.getpid(),
            supervisor_state=self._state,
            collector_pid=getattr(self._runner, "pid", None) if self._runner.is_alive() else None,
            collector_running=bool(self._runner.is_alive()),
            last_fresh_status_at=None if snap.last_tick_at is None else snap.last_tick_at.isoformat(),
            auth_state=("VALID" if snap.auth_valid else "INVALID") if auth_last is None else auth_last.state,
            auth_detail=None if auth_last is None else auth_last.detail,
            db_available=bool(snap.db_available),
            restart_attempts=self._attempt_count,
            last_reason=self._last_reason,
            clock_event=self._last_clock_event,
            updated_at=now.astimezone(timezone.utc).isoformat(),
            active_alert_conditions=conditions() if callable(conditions) else {},
        )
        write_state_atomic(self._state_path, record)

    def stop(self) -> None:
        try:
            super().stop()
        finally:
            close = getattr(self._runner, "close", None)
            if callable(close):
                close()


class AtomicSingleInstanceLock(SingleInstanceCollectorLock):
    """Serialises acquisition with an exclusive-create claim file and writes the lock atomically,
    closing the check-then-write race between two supervisors starting at once."""

    def __init__(self, lock_path: str | Path, *, stale_claim_seconds: float = 30.0, **kwargs: Any) -> None:
        super().__init__(lock_path, **kwargs)
        self._claim_path = self._lock_path.with_name(self._lock_path.name + ".claim")
        self._stale_claim = float(stale_claim_seconds)

    def _take_claim(self) -> int:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                return os.open(self._claim_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    age = datetime.now().timestamp() - self._claim_path.stat().st_mtime
                except OSError:
                    continue
                if age <= self._stale_claim:
                    break
                try:
                    self._claim_path.unlink()
                except OSError:
                    break
        raise DuplicateCollectorError(f"Lock acquisition already in progress at {self._claim_path}")

    def acquire(self) -> LockRecord:
        fd = self._take_claim()
        try:
            if self.is_locked_by_other():
                raise DuplicateCollectorError(f"Active collector lock already held at {self._lock_path}")
            current = self._inspector.current()
            record = LockRecord(
                host=current.host,
                pid=current.pid,
                started_at_iso=current.started_at.astimezone(timezone.utc).isoformat(),
                role=self._role,
            )
            tmp = self._lock_path.with_name(f"{self._lock_path.name}.{current.pid}.tmp")
            tmp.write_text(json.dumps({"host": record.host, "pid": record.pid,
                                       "started_at": record.started_at_iso, "role": record.role},
                                      sort_keys=True), encoding="utf-8")
            os.replace(tmp, self._lock_path)
            self._owned_identity = current
            return record
        finally:
            os.close(fd)
            try:
                self._claim_path.unlink()
            except OSError:
                pass
