"""Bounded collector process supervision and automatic recovery (L10.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Callable, Protocol

from src.integrations.kite.feed_health import (
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
)
from src.market_data.session import IST, require_aware
from src.monitoring.alerts import (
    ALERT_COLLECTOR_RECOVERY_SUCCEEDED,
    ALERT_COLLECTOR_RESTART_INITIATED,
    ALERT_RECOVERY_FAILED,
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    AlertManager,
)
from src.monitoring.health import OperationalFeedMonitor, SubsystemHealthSnapshot
from src.monitoring.lock import SingleInstanceCollectorLock

# RecoveryPolicy confirmation/grace baseline (3 status intervals = 45s).
DEFAULT_STATUS_INTERVAL_SECONDS = 15
# Collector status records are flushed every 5s so 15s tick_stale_after_seconds has 3x headroom.
COLLECTOR_STATUS_FLUSH_INTERVAL_SECONDS = 5

RECOVERY_IDLE = "RECOVERY_IDLE"
RECOVERY_MONITORING = "RECOVERY_MONITORING"
RECOVERY_BACKOFF_WAIT = "RECOVERY_BACKOFF_WAIT"
RECOVERY_RESTARTING = "RECOVERY_RESTARTING"
RECOVERY_WAITING_FOR_AUTH = "RECOVERY_WAITING_FOR_AUTH"
RECOVERY_WAITING_FOR_DB = "RECOVERY_WAITING_FOR_DB"
RECOVERY_SUCCEEDED = "RECOVERY_SUCCEEDED"
RECOVERY_FAILED = "RECOVERY_FAILED"


@dataclass(frozen=True)
class RecoveryPolicy:
    """Bounded retry and exponential backoff configuration."""

    max_restart_attempts: int = 5
    base_backoff_seconds: float = 5.0
    max_backoff_seconds: float = 120.0
    backoff_multiplier: float = 2.0
    # Fresh healthy evidence must hold continuously for this long, measured from the first healthy
    # observation after a restart. Default: 3 status intervals, i.e. three collector status records
    # (one every DEFAULT_STATUS_INTERVAL_SECONDS) must agree, so a single sample cannot reset counters.
    healthy_confirmation_seconds: float = 3.0 * DEFAULT_STATUS_INTERVAL_SECONDS
    # After a restart, the new launch must produce a status record within this grace, or the attempt fails.
    status_evidence_grace_seconds: float = 3.0 * DEFAULT_STATUS_INTERVAL_SECONDS
    # Bounded buffer after the first expected 1m/5m candle close for builder + status JSONL emission.
    startup_candle_buffer_seconds: float = float(DEFAULT_STATUS_INTERVAL_SECONDS) + 5.0

    def __post_init__(self) -> None:
        if self.max_restart_attempts < 1:
            raise ValueError("max_restart_attempts must be >= 1")
        if self.healthy_confirmation_seconds < 0:
            raise ValueError("healthy_confirmation_seconds must be >= 0")
        if self.status_evidence_grace_seconds < 0:
            raise ValueError("status_evidence_grace_seconds must be >= 0")
        if self.startup_candle_buffer_seconds < 0:
            raise ValueError("startup_candle_buffer_seconds must be >= 0")
        if self.base_backoff_seconds <= 0 or self.max_backoff_seconds < self.base_backoff_seconds:
            raise ValueError("Invalid backoff seconds configuration")
        if self.backoff_multiplier < 1.0:
            raise ValueError("backoff_multiplier must be >= 1.0")

    def backoff_for_attempt(self, attempt_index: int) -> float:
        """Compute exponential backoff seconds for zero-based attempt_index."""
        delay = self.base_backoff_seconds * (self.backoff_multiplier ** max(0, attempt_index))
        return min(delay, self.max_backoff_seconds)


@dataclass(frozen=True)
class RecoveryStatus:
    """Observable snapshot of recovery supervisor state."""

    state: str
    attempt_count: int
    consecutive_failures: int
    next_retry_at: datetime | None
    last_restart_at: datetime | None
    last_recovery_at: datetime | None
    last_reason: str | None
    escalated: bool


class SupervisorStartRefused(RuntimeError):
    """The supervisor refused to launch a collector: database readiness was not established (P0.3)."""

    def __init__(self, reason_code: str):
        super().__init__(reason_code)
        self.reason_code = reason_code


class CollectorProcessRunner(Protocol):
    """Abstraction over starting, polling, stopping, and reading status of collector_cli."""

    def start(self) -> None:
        """Start the collector process."""

    def is_alive(self) -> bool:
        """True if the collector process is currently running."""

    def stop(self) -> None:
        """Gracefully stop the collector process if running."""

    def latest_status_summary(self) -> dict[str, Any] | None:
        """Return latest collector status dictionary, if available."""


# The collector keeps Kite candles in memory only; it must never receive a database DSN.
COLLECTOR_WITHHELD_ENV = ("NIFTY_OPS_DSN", "DATABASE_URL")
ISOLATED_TEST_RUN_ENV = "QORVEX_ISOLATED_TEST_RUN"
_REAL_POPEN = subprocess.Popen


def collector_child_env(environ: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if environ is None else environ)
    for name in COLLECTOR_WITHHELD_ENV:
        env.pop(name, None)
    return env


def refuse_real_launch_in_isolated_run(popen: Any) -> None:
    """Never spawn a real collector process from an isolated test run (fake Popen is allowed)."""
    if os.environ.get(ISOLATED_TEST_RUN_ENV) == "1" and popen is _REAL_POPEN:
        raise RuntimeError("collector launch refused inside an isolated test run")


class SubprocessCollectorRunner:
    """Runs src.integrations.kite.collector_cli as a supervised child process."""

    def __init__(
        self,
        *,
        status_log_path: str | Path,
        calendar_path: str | Path = "config/nse_calendar.json",
        python_executable: str | None = None,
        status_interval_seconds: int = DEFAULT_STATUS_INTERVAL_SECONDS,
        stale_seconds: int = 15,
    ) -> None:
        self._status_log_path = Path(status_log_path)
        self._calendar_path = str(calendar_path)
        self._python = python_executable or sys.executable
        self._status_interval_seconds = status_interval_seconds
        self._stale_seconds = stale_seconds
        self._proc: subprocess.Popen[Any] | None = None
        self._status_offset: int | None = None

    def start(self) -> None:
        if self.is_alive():
            return
        refuse_real_launch_in_isolated_run(subprocess.Popen)
        self._status_log_path.parent.mkdir(parents=True, exist_ok=True)
        child_env = collector_child_env()
        cmd = [
            self._python,
            "-m",
            "src.integrations.kite.collector_cli",
            "--reconcile",
            "--status-interval-seconds",
            str(self._status_interval_seconds),
            "--stale-seconds",
            str(self._stale_seconds),
            "--status-log-path",
            str(self._status_log_path),
            "--calendar-path",
            self._calendar_path,
        ]
        self._mark_launch()
        self._proc = subprocess.Popen(cmd, env=child_env)

    def _mark_launch(self) -> None:
        """Remember the status-log size at launch. Only records appended after this point are launch evidence."""
        try:
            self._status_offset = self._status_log_path.stat().st_size
        except FileNotFoundError:
            self._status_offset = 0

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self) -> None:
        if self._proc is None:
            return
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=5)
        self._proc = None

    def latest_status_summary(self) -> dict[str, Any] | None:
        if not self._status_log_path.exists():
            return None
        try:
            lines = self._status_log_path.read_text(encoding="utf-8").splitlines()
            for line in reversed(lines):
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                if isinstance(payload, dict) and isinstance(payload.get("status"), dict):
                    return payload["status"]
        except Exception:
            return None
        return None

    def fresh_status_summary(self) -> dict[str, Any] | None:
        """Newest status record appended since the last launch, or None. Older records are never evidence."""
        if self._status_offset is None:
            return None
        try:
            with self._status_log_path.open("rb") as handle:
                handle.seek(self._status_offset)
                data = handle.read()
        except OSError:
            return None
        complete_lines = data.split(b"\n")[:-1]  # a trailing partial line is not evidence yet
        for raw in reversed(complete_lines):
            text = raw.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            try:
                payload = json.loads(text)
            except ValueError:
                continue
            if isinstance(payload, dict) and isinstance(payload.get("status"), dict):
                return payload["status"]
        return None


class CollectorRecoverySupervisor:
    """Supervises a single collector instance with bounded exponential-backoff recovery."""

    def __init__(
        self,
        *,
        runner: CollectorProcessRunner,
        monitor: OperationalFeedMonitor,
        lock: SingleInstanceCollectorLock,
        alert_manager: AlertManager | None = None,
        policy: RecoveryPolicy | None = None,
        now_fn: Callable[[], datetime] | None = None,
        readiness: Callable[[], Any] | None = None,
    ) -> None:
        self._runner = runner
        self._readiness = readiness
        self._monitor = monitor
        self._lock = lock
        self._alerts = alert_manager or AlertManager()
        self._policy = policy or RecoveryPolicy()
        self._now_fn = now_fn or (lambda: datetime.now(IST))

        self._state = RECOVERY_IDLE
        self._attempt_count = 0
        self._consecutive_failures = 0
        self._next_retry_at: datetime | None = None
        self._last_restart_at: datetime | None = None
        self._last_recovery_at: datetime | None = None
        self._last_reason: str | None = None
        self._escalated = False
        self._recovery_in_progress = False
        self._healthy_since: datetime | None = None
        self._awaiting_evidence = False

    def start(self) -> None:
        """Verify database readiness, then acquire the single-instance lock and start the collector.

        Initial launch uses the same status-evidence grace as a restart: missing JSONL before the
        first post-launch status record is not treated as FEED_DISCONNECTED.
        """
        self._require_ready()
        self._lock.acquire()
        self._awaiting_evidence = True
        self._last_restart_at = require_aware(self._now_fn(), "now").astimezone(IST)
        self._runner.start()
        self._state = RECOVERY_MONITORING

    def stop(self) -> None:
        """Stop the supervised collector and release the single-instance lock."""
        try:
            self._runner.stop()
        finally:
            self._lock.release()
            if self._state != RECOVERY_FAILED:
                self._state = RECOVERY_IDLE

    def status(self) -> RecoveryStatus:
        return RecoveryStatus(
            state=self._state,
            attempt_count=self._attempt_count,
            consecutive_failures=self._consecutive_failures,
            next_retry_at=self._next_retry_at,
            last_restart_at=self._last_restart_at,
            last_recovery_at=self._last_recovery_at,
            last_reason=self._last_reason,
            escalated=self._escalated,
        )

    def _schedule_or_escalate(self, now: datetime, reason: str) -> None:
        if self._attempt_count >= self._policy.max_restart_attempts:
            self._state = RECOVERY_FAILED
            self._escalated = True
            self._next_retry_at = None
            self._last_reason = reason
            self._alerts.emit(
                event_type=ALERT_RECOVERY_FAILED,
                severity=SEVERITY_CRITICAL,
                message=(
                    f"Collector recovery exhausted max attempts "
                    f"({self._policy.max_restart_attempts}): {reason}"
                ),
                occurred_at=now,
                details={"attempt_count": self._attempt_count, "reason": reason},
            )
            return

        delay_seconds = self._policy.backoff_for_attempt(self._attempt_count)
        self._next_retry_at = now + timedelta(seconds=delay_seconds)
        self._state = RECOVERY_BACKOFF_WAIT
        self._last_reason = reason
        self._recovery_in_progress = True

    def _execute_restart(self, now: datetime, reason: str) -> None:
        result = self._readiness_result()
        if result is not None and not result.ready:
            # No collector launch without established database readiness; retried on the bounded schedule.
            self._handle_db_outage(now, f"collector launch blocked: {result.reason_code}")
            return
        self._state = RECOVERY_RESTARTING
        self._healthy_since = None
        self._awaiting_evidence = True
        self._attempt_count += 1
        self._consecutive_failures += 1
        self._last_restart_at = now
        self._next_retry_at = None
        self._last_reason = reason
        self._recovery_in_progress = True

        self._alerts.emit(
            event_type=ALERT_COLLECTOR_RESTART_INITIATED,
            severity=SEVERITY_WARNING,
            message=f"Initiating collector restart attempt {self._attempt_count}: {reason}",
            occurred_at=now,
            details={"attempt": self._attempt_count, "reason": reason},
        )
        self._runner.stop()
        self._runner.start()
        self._state = RECOVERY_MONITORING

    def _evidence_summary(self) -> dict[str, Any] | None:
        """Fresh, launch-scoped status evidence for health decisions.

        Fail closed: a runner without fresh_status_summary() supplies no evidence. latest_status_summary()
        is never a fallback, because it can return a record written before the current launch.
        """
        fresh = getattr(self._runner, "fresh_status_summary", None)
        if not callable(fresh):
            return None
        return fresh()

    def _readiness_result(self) -> Any | None:
        return None if self._readiness is None else self._readiness()

    def _require_ready(self) -> None:
        result = self._readiness_result()
        if result is not None and not result.ready:
            self._last_reason = result.reason_code
            raise SupervisorStartRefused(result.reason_code)

    def _confirmation_elapsed(self, now: datetime) -> bool:
        """True once fresh healthy observations have held continuously for the confirmation window."""
        if self._healthy_since is None:
            return False
        return now - self._healthy_since >= timedelta(seconds=self._policy.healthy_confirmation_seconds)

    def _evidence_grace_elapsed(self, now: datetime) -> bool:
        if self._last_restart_at is None:
            return True
        return now - self._last_restart_at >= timedelta(seconds=self._policy.status_evidence_grace_seconds)

    def _tick_stale_limit_seconds(self) -> float:
        thresholds = getattr(self._monitor, "_thresholds", None)
        if thresholds is not None and getattr(thresholds, "tick_stale_after_seconds", None) is not None:
            return float(thresholds.tick_stale_after_seconds)
        return 15.0

    @staticmethod
    def _parse_status_timestamp(value: Any) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return require_aware(value, "last_tick_at").astimezone(IST)
        text = str(value).strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(IST)

    def _summary_has_fresh_ticks(self, summary: dict[str, Any] | None, now: datetime) -> bool:
        """True when JSONL evidence shows a connected feed with a recent last_tick_at."""
        if not isinstance(summary, dict) or not summary.get("connected"):
            return False
        last_tick_at = self._parse_status_timestamp(summary.get("last_tick_at"))
        if last_tick_at is None:
            return False
        age = (now - last_tick_at).total_seconds()
        return age <= self._tick_stale_limit_seconds()

    def _first_candle_deadline(self, step_minutes: int) -> datetime | None:
        """Bounded deadline for the first completed candle of `step_minutes` after launch/restart."""
        if self._last_restart_at is None:
            return None
        launch = self._last_restart_at
        bucket_open = launch.replace(
            minute=(launch.minute // step_minutes) * step_minutes,
            second=0,
            microsecond=0,
        )
        first_completion = bucket_open + timedelta(minutes=step_minutes)
        return first_completion + timedelta(seconds=self._policy.startup_candle_buffer_seconds)

    def _within_startup_candle_grace(
        self,
        snap: SubsystemHealthSnapshot,
        summary: dict[str, Any] | None,
        now: datetime,
    ) -> bool:
        """Allow missing 1m/5m completed candles only until their first post-launch close + buffer,
        and only while genuine fresh tick evidence is present.
        """
        if snap.feed_overall_state != HEALTH_FEED_STALE or self._last_restart_at is None:
            return False
        if "tick_stream_stale" in snap.reasons or not self._summary_has_fresh_ticks(summary, now):
            return False
        candle_reasons = [r for r in snap.reasons if r in ("1m_candle_stale", "5m_candle_stale")]
        if not candle_reasons:
            return False
        if "1m_candle_stale" in candle_reasons:
            deadline_1m = self._first_candle_deadline(1)
            if deadline_1m is None or now >= deadline_1m:
                return False
        if "5m_candle_stale" in candle_reasons:
            deadline_5m = self._first_candle_deadline(5)
            if deadline_5m is None or now >= deadline_5m:
                return False
        return True

    def _handle_db_outage(self, now: datetime, reason: str) -> None:
        """Database readiness is not established: the collector stays stopped; re-checks are bounded.

        Entering the outage schedules the first re-check. Each re-check at its scheduled time that still
        finds the database unavailable counts as one failed recovery attempt, through the same
        ``_schedule_or_escalate`` used for collector failures, so exhaustion escalates to RECOVERY_FAILED.
        """
        self._healthy_since = None
        if self._runner.is_alive():
            self._runner.stop()
        self._recovery_in_progress = True
        self._last_reason = reason
        if self._state != RECOVERY_WAITING_FOR_DB:
            self._state = RECOVERY_WAITING_FOR_DB
            self._next_retry_at = now + timedelta(seconds=self._policy.backoff_for_attempt(self._attempt_count))
            return
        if self._next_retry_at is not None and now >= self._next_retry_at:
            self._attempt_count += 1
            self._consecutive_failures += 1
            self._next_retry_at = None
            self._schedule_or_escalate(now, reason)
            if self._state == RECOVERY_BACKOFF_WAIT:
                self._state = RECOVERY_WAITING_FOR_DB

    def step(self, now: datetime | None = None) -> SubsystemHealthSnapshot:
        """Perform one deterministic supervision & recovery evaluation cycle."""
        current_now = require_aware(now or self._now_fn(), "now").astimezone(IST)
        alive = self._runner.is_alive()
        summary = self._evidence_summary()
        deferred_alerts = callable(getattr(self._monitor, "emit_alerts_for", None))
        if deferred_alerts:
            snap = self._monitor.assess(
                collector_summary=summary,
                collector_alive=alive,
                now=current_now,
                emit_alerts=False,
            )
        else:
            snap = self._monitor.assess(
                collector_summary=summary,
                collector_alive=alive,
                now=current_now,
            )

        def _flush_alerts() -> None:
            if deferred_alerts:
                self._monitor.emit_alerts_for(snap)

        if self._state == RECOVERY_FAILED:
            _flush_alerts()
            return snap

        # 1. Auth/Session expiry: park without spin-restarting until renewed
        if not snap.auth_valid or snap.reconciliation_session_expired:
            _flush_alerts()
            self._state = RECOVERY_WAITING_FOR_AUTH
            self._healthy_since = None
            self._last_reason = "Kite session expired or invalid"
            self._recovery_in_progress = True
            return snap

        # 2. Database outage: keep the collector stopped; bounded, escalating re-checks
        if not snap.db_available:
            _flush_alerts()
            self._handle_db_outage(current_now, "PostgreSQL unavailable")
            return snap

        # 3. Coming back from WAITING_FOR_AUTH or WAITING_FOR_DB
        if self._state in (RECOVERY_WAITING_FOR_AUTH, RECOVERY_WAITING_FOR_DB):
            _flush_alerts()
            self._execute_restart(
                current_now,
                "Dependency restored (auth/DB); restarting collector for clean WebSocket + reconciliation",
            )
            return snap

        # 4. If waiting in backoff, execute restart once backoff expires
        if self._state == RECOVERY_BACKOFF_WAIT:
            _flush_alerts()
            if self._next_retry_at is not None and current_now >= self._next_retry_at:
                self._execute_restart(current_now, self._last_reason or "Backoff elapsed")
            return snap

        # 5. Healthy on fresh evidence only: counters reset after continuous confirmation
        if snap.is_operational_healthy and summary is not None:
            _flush_alerts()
            self._awaiting_evidence = False
            if self._recovery_in_progress:
                if self._healthy_since is None:
                    self._healthy_since = current_now
                if self._confirmation_elapsed(current_now):
                    self._state = RECOVERY_SUCCEEDED
                    self._last_recovery_at = current_now
                    self._recovery_in_progress = False
                    self._healthy_since = None
                    self._consecutive_failures = 0
                    self._attempt_count = 0
                    self._alerts.emit(
                        event_type=ALERT_COLLECTOR_RECOVERY_SUCCEEDED,
                        severity=SEVERITY_INFO,
                        message="Collector recovered and operational feed health is healthy",
                        occurred_at=current_now,
                    )
            self._state = RECOVERY_MONITORING
            return snap
        self._healthy_since = None

        # 5b. After initial start or restart, wait for the first post-launch status record
        # without emitting false FEED_DISCONNECTED alerts while summary is still None.
        if self._awaiting_evidence:
            if alive and summary is None:
                if not self._evidence_grace_elapsed(current_now):
                    return snap
                _flush_alerts()
                self._awaiting_evidence = False
                self._schedule_or_escalate(current_now, "no collector status evidence after launch")
                return snap
            self._awaiting_evidence = False

        # 6. Failure conditions requiring bounded restart
        if not alive:
            _flush_alerts()
            self._schedule_or_escalate(current_now, "Collector process exited unexpectedly")
            return snap

        if snap.is_market_open and snap.feed_overall_state in (
            HEALTH_FEED_DISCONNECTED,
            HEALTH_FEED_STALE,
        ):
            # Bounded post-launch candle-evidence allowance: completed-candle timestamps are absent
            # until the first 1m/5m bar closes after launch/restart. Only suppress HEALTH_FEED_STALE
            # when genuine fresh ticks exist and only for candle timeframes still before their first
            # expected close + buffer. Once the deadline passes, fail closed as usual.
            if self._within_startup_candle_grace(snap, summary, current_now):
                return snap
            _flush_alerts()
            self._schedule_or_escalate(
                current_now,
                f"Active-session feed unhealthy: {snap.feed_overall_state}",
            )
            return snap

        _flush_alerts()
        return snap

    def run_forever(
        self,
        *,
        poll_interval_seconds: float = 5.0,
        max_cycles: int | None = None,
    ) -> None:
        """Run the supervision loop until stopped or max_cycles reached."""
        self.start()
        cycles = 0
        try:
            while max_cycles is None or cycles < max_cycles:
                self.step()
                cycles += 1
                if self._state == RECOVERY_FAILED:
                    break
                time.sleep(poll_interval_seconds)
        finally:
            self.stop()
