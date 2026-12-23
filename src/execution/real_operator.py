"""REAL read-only runtime operator controller (R1.5).

Manages session-scoped enablement, start/stop/status, prerequisite observation,
and reconciliation lifecycle for ``RealExecutionRuntime``.

Does not place, modify, or cancel orders. Does not flip ``REAL_EXECUTION_AVAILABLE``.
Does not terminate the independent market-data collector. Does not auto-start.
Enablement is in-memory only and resets when the process/operator is reconstructed.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from src.execution.broker_read import BrokerReadPort
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.kite_read_provider import (
    AuthenticatedKiteClientProvider,
    KiteReadDependencyError,
    compose_kite_read_stack,
)
from src.execution.real_prerequisites import (
    PrerequisiteObservation,
    observe_real_prerequisites,
)
from src.execution.real_runtime import (
    RealExecutionRuntime,
    RealRuntimeError,
    build_real_execution_runtime,
)
from src.execution.reconciliation_schedule import (
    ReconciliationSchedulePolicy,
    real_schedule_policy,
)

APP_IDLE = "IDLE"
APP_ENABLED = "ENABLED"
APP_RUNNING = "RUNNING"
APP_STOPPING = "STOPPING"
APP_STOPPED = "STOPPED"
APP_REFUSED = "REFUSED"


class RealOperatorError(RuntimeError):
    """Operator refused an action (fail closed)."""


@dataclass
class RealOperatorPaths:
    """Non-secret filesystem paths for REAL read-only operation."""

    ledger: Path
    desk_config: Path | None = None
    collector_status_log: Path | None = None


@dataclass
class RealOperatorHealthBindings:
    """Injected authoritative health sources. Missing sources fail closed."""

    collector_source: Any | None = None
    underlying_feed: Any | None = None
    options_feed: Any | None = None
    max_collector_evidence_age_seconds: int | None = None


@dataclass
class RealReadOnlyOperator:
    """Single-session operator for the REAL read-only runtime."""

    paths: RealOperatorPaths
    health: RealOperatorHealthBindings = field(default_factory=RealOperatorHealthBindings)
    broker_read: BrokerReadPort | None = None
    provider: AuthenticatedKiteClientProvider | None = None
    schedule: ReconciliationSchedulePolicy | None = None
    # When True and no broker_read/provider injected, compose from LocalTokenStore.
    # Network occurs only on explicit start reconciliation — never at construction.
    allow_production_kite_read: bool = False

    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _app_state: str = field(default=APP_IDLE, init=False)
    _session_enabled: bool = field(default=False, init=False)
    _runtime: RealExecutionRuntime | None = field(default=None, init=False, repr=False)
    _confirmed_risk_fingerprint: str | None = field(default=None, init=False)
    _confirmed_risk_at: str | None = field(default=None, init=False)
    _confirmed_risk_profile_id: str | None = field(default=None, init=False)
    _last_refuse_reason: str | None = field(default=None, init=False)
    _last_status_snapshot: dict[str, Any] = field(default_factory=dict, init=False)
    _last_prereq_observation: dict[str, Any] = field(default_factory=dict, init=False)
    _notes: list[dict[str, str]] = field(default_factory=list, init=False)

    _active: ClassVar[RealReadOnlyOperator | None] = None

    def __post_init__(self) -> None:
        self.paths = RealOperatorPaths(
            ledger=Path(self.paths.ledger),
            desk_config=(
                None if self.paths.desk_config is None else Path(self.paths.desk_config)
            ),
            collector_status_log=(
                None
                if self.paths.collector_status_log is None
                else Path(self.paths.collector_status_log)
            ),
        )
        if self.schedule is None:
            self.schedule = real_schedule_policy(periodic_interval_seconds=30)
        for forbidden in ("place_order", "modify_order", "cancel_order", "submit_order"):
            if hasattr(self, forbidden) and callable(getattr(self, forbidden)):
                raise RealOperatorError(f"forbidden_order_api_surface:{forbidden}")

    def _note(self, kind: str, detail: str) -> None:
        self._notes.append(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "kind": kind,
                "detail": detail[:300],
            }
        )
        if len(self._notes) > 50:
            self._notes = self._notes[-50:]

    def _bind_collector_if_needed(self) -> None:
        """Attach CollectorStatusSource from path when not already injected."""
        if self.health.collector_source is not None:
            return
        if self.paths.collector_status_log is None:
            return
        from src.desk_ops.health import CollectorStatusSource

        self.health.collector_source = CollectorStatusSource(
            status_log_path=self.paths.collector_status_log,
            process_alive=None,  # UNKNOWN process is fail-closed unless tests inject liveness
        )

    def observe_prerequisites(self, now: datetime | None = None) -> PrerequisiteObservation:
        clock = now or datetime.now(timezone.utc)
        self._bind_collector_if_needed()
        obs = observe_real_prerequisites(
            now=clock,
            desk_config_path=self.paths.desk_config,
            confirmed_risk_fingerprint=self._confirmed_risk_fingerprint,
            collector_source=self.health.collector_source,
            underlying_feed=self.health.underlying_feed,
            options_feed=self.health.options_feed,
            max_collector_evidence_age_seconds=(
                self.health.max_collector_evidence_age_seconds
            ),
        )
        self._last_prereq_observation = obs.to_dict()
        return obs

    @property
    def session_real_enabled(self) -> bool:
        return self._session_enabled

    def confirm_risk_profile(self) -> dict[str, Any]:
        """Explicit owner confirmation of the active desk_config risk profile."""
        with self._lock:
            if self.paths.desk_config is None:
                raise RealOperatorError("risk_confirm_refused:desk_config_path_missing")
            try:
                from src.desk_ops.owner_inputs import OwnerInputError, load_active_risk_profile

                profile = load_active_risk_profile(self.paths.desk_config)
            except Exception as error:  # noqa: BLE001
                raise RealOperatorError(
                    f"risk_confirm_refused:{type(error).__name__}:{error}"
                ) from error
            fp = profile.get("fingerprint")
            if not fp:
                raise RealOperatorError("risk_confirm_refused:fingerprint_missing")
            self._confirmed_risk_fingerprint = str(fp)
            self._confirmed_risk_at = datetime.now(timezone.utc).isoformat()
            self._confirmed_risk_profile_id = (
                None
                if profile.get("risk_profile_id") is None
                else str(profile.get("risk_profile_id"))
            )
            self._note(
                "risk_profile_confirmed",
                f"profile={self._confirmed_risk_profile_id}",
            )
            return {
                "risk_profile_id": self._confirmed_risk_profile_id,
                "fingerprint_present": True,
                "confirmed_at": self._confirmed_risk_at,
                "owner_approved": True,
                "confirmation": "session_confirmed",
            }

    def confirm_test_risk_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Test helper: confirm an in-memory validated profile fingerprint."""
        with self._lock:
            from src.desk_ops.risk_profile import (
                assign_profile_identity,
                fingerprint_profile,
                validate_profile_dict,
            )

            config, errors = validate_profile_dict(profile)
            if errors:
                raise RealOperatorError("risk_confirm_refused:" + ";".join(errors))
            del config  # validated; identity from profile dict
            identified = dict(profile)
            if not identified.get("risk_profile_id"):
                identified = assign_profile_identity(identified)
            fp = fingerprint_profile(identified)
            self._confirmed_risk_fingerprint = fp
            self._confirmed_risk_at = datetime.now(timezone.utc).isoformat()
            self._confirmed_risk_profile_id = identified.get("risk_profile_id")
            return {
                "risk_profile_id": self._confirmed_risk_profile_id,
                "fingerprint_present": True,
                "confirmed_at": self._confirmed_risk_at,
                "confirmation": "session_confirmed_test",
            }

    def enable_session(self, *, explicit: bool) -> dict[str, Any]:
        """Session-scoped REAL enablement. Does not start runtime or enable orders."""
        with self._lock:
            if not explicit:
                raise RealOperatorError("session_enablement_requires_explicit_true")
            if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
                raise RealOperatorError("refused:order_mutation_gate_must_remain_disabled")
            self._session_enabled = True
            self._app_state = APP_ENABLED
            self._last_refuse_reason = None
            self._note("session_enabled", "read_only")
            return {"session_real_enabled": True, "order_mutation_enabled": False}

    def _compose_runtime(self, prereqs) -> RealExecutionRuntime:
        schedule = self.schedule or real_schedule_policy()
        if self.broker_read is not None:
            stack = compose_kite_read_stack(
                ledger_path=self.paths.ledger,
                broker_read=self.broker_read,
                schedule=schedule,
            )
        elif self.provider is not None:
            stack = compose_kite_read_stack(
                ledger_path=self.paths.ledger,
                provider=self.provider,
                schedule=schedule,
            )
        elif self.allow_production_kite_read:
            provider = AuthenticatedKiteClientProvider.from_project_defaults()
            if not provider.session_present():
                raise RealOperatorError("kite_session_missing")
            stack = compose_kite_read_stack(
                ledger_path=self.paths.ledger,
                provider=provider,
                schedule=schedule,
            )
        else:
            raise RealOperatorError(
                "broker_read_not_configured: inject broker_read/provider for tests, "
                "or set allow_production_kite_read=True for explicit production read path"
            )
        return build_real_execution_runtime(stack=stack, prerequisites=prereqs)

    def start(
        self, *, now: datetime | None = None, after_restart: bool = False
    ) -> dict[str, Any]:
        """Start REAL read-only runtime after enablement + prerequisite checks."""
        with self._lock:
            if RealReadOnlyOperator._active is not None and RealReadOnlyOperator._active is not self:
                raise RealOperatorError("duplicate_real_runtime_refused")
            if self._runtime is not None and self._runtime.started:
                raise RealOperatorError("duplicate_start_refused: already running")
            if not self._session_enabled:
                self._app_state = APP_REFUSED
                self._last_refuse_reason = "session_real_not_enabled"
                raise RealOperatorError(self._last_refuse_reason)
            if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
                raise RealOperatorError("refused:order_mutation_gate_must_remain_disabled")

            clock = now or datetime.now(timezone.utc)
            obs = self.observe_prerequisites(clock)
            if obs.gaps or obs.prerequisites.missing_reasons():
                self._app_state = APP_REFUSED
                reason = "startup_refused:" + ",".join(obs.gaps[:12])
                self._last_refuse_reason = reason
                self._note("startup_refused", reason)
                raise RealOperatorError(reason)

            runtime: RealExecutionRuntime | None = None
            try:
                runtime = self._compose_runtime(obs.prerequisites)
                runtime.enable_session_real(explicit=True)
                runtime.start(now=clock, after_restart=after_restart)
            except (RealRuntimeError, KiteReadDependencyError, RealOperatorError) as error:
                self._app_state = APP_REFUSED
                self._last_refuse_reason = str(error)
                self._note("startup_failed", str(error)[:300])
                if runtime is not None:
                    try:
                        runtime.close()
                    except Exception:  # noqa: BLE001
                        pass
                self._runtime = None
                raise RealOperatorError(f"startup_failed:{error}") from error
            except Exception as error:  # noqa: BLE001
                self._app_state = APP_REFUSED
                self._last_refuse_reason = f"{type(error).__name__}:{error}"
                self._note("startup_failed", self._last_refuse_reason[:300])
                if runtime is not None:
                    try:
                        runtime.close()
                    except Exception:  # noqa: BLE001
                        pass
                self._runtime = None
                raise RealOperatorError(f"startup_failed:{type(error).__name__}") from error

            self._runtime = runtime
            RealReadOnlyOperator._active = self
            self._app_state = APP_RUNNING
            self._last_refuse_reason = None
            payload = self._status_unlocked()
            self._last_status_snapshot = payload
            self._note("started", "read_only_runtime")
            return payload

    def stop(self) -> dict[str, Any]:
        """Stop runtime, clear session enablement, preserve diagnostic evidence.

        Does not stop or signal the independent market-data collector.
        """
        with self._lock:
            self._app_state = APP_STOPPING
            evidence = self._status_unlocked()
            self._last_status_snapshot = evidence
            if self._runtime is not None:
                try:
                    self._runtime.disable_session_real()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    self._runtime.close()
                except Exception:  # noqa: BLE001
                    pass
                self._runtime = None
            self._session_enabled = False
            if RealReadOnlyOperator._active is self:
                RealReadOnlyOperator._active = None
            self._app_state = APP_STOPPED
            self._note("stopped", "session_enablement_cleared")
            out = dict(evidence)
            out["app_state"] = APP_STOPPED
            out["session_real_enabled"] = False
            out["started"] = False
            out["ready"] = False
            out["collector_untouched"] = True
            return out

    def tick(self, now: datetime | None = None) -> dict[str, Any]:
        """Run periodic reconciliation when due. Refused if not running."""
        with self._lock:
            if self._runtime is None or not self._runtime.started:
                raise RealOperatorError("runtime_not_running")
            clock = now or datetime.now(timezone.utc)
            report = self._runtime.maybe_run_periodic(clock)
            payload = self._status_unlocked()
            payload["periodic_ran"] = report is not None
            if report is not None:
                payload["periodic_ok"] = report.ok
                if not report.ok:
                    self._note("periodic_mismatch", ",".join(d.code for d in report.discrepancies)[:200])
            self._last_status_snapshot = payload
            return payload

    def recover_uncertain(self, *, now: datetime | None = None) -> dict[str, Any]:
        with self._lock:
            if self._runtime is None or not self._runtime.started:
                raise RealOperatorError("runtime_not_running")
            clock = now or datetime.now(timezone.utc)
            report = self._runtime.recover_uncertain_orders(now=clock)
            payload = self._status_unlocked()
            payload["recovery_ok"] = report.ok
            self._last_status_snapshot = payload
            return payload

    def reconcile_before_admission(self, *, now: datetime | None = None) -> dict[str, Any]:
        with self._lock:
            if self._runtime is None or not self._runtime.started:
                raise RealOperatorError("runtime_not_running")
            clock = now or datetime.now(timezone.utc)
            report = self._runtime.reconcile_before_admission(now=clock)
            payload = self._status_unlocked()
            payload["pre_admission_ok"] = report.ok
            if not report.ok:
                payload["admissions_blocked"] = True
            self._last_status_snapshot = payload
            return payload

    def admissions_allowed(self) -> tuple[bool, str | None]:
        with self._lock:
            if self._runtime is None or not self._runtime.started:
                return False, "runtime_not_running"
            return self._runtime.admissions_allowed()

    def _status_unlocked(self) -> dict[str, Any]:
        blocked_reasons: list[str] = []
        if not self._session_enabled:
            blocked_reasons.append("session_real_not_enabled")
        if self._last_refuse_reason:
            blocked_reasons.append(self._last_refuse_reason)

        runtime_status: dict[str, Any] = {}
        if self._runtime is not None:
            runtime_status = self._runtime.status().to_dict()
            if not runtime_status.get("ready"):
                blocked_reasons.extend(list(runtime_status.get("refuse_reasons") or []))
        else:
            runtime_status = {
                "broker_connection_state": "not_composed",
                "last_successful_reconciliation_at": None,
                "reconciliation_status": "not_run",
                "open_broker_order_count": None,
                "broker_position_count": None,
                "unresolved_discrepancy_count": 0,
                "real_execution_gate_status": "session_disabled"
                if not self._session_enabled
                else "session_enabled_not_started",
                "session_real_enabled": self._session_enabled,
                "started": False,
                "ready": False,
                "order_mutation_enabled": False,
            }

        # Redact: never include tokens or account ids.
        payload = {
            "app_state": self._app_state,
            "execution_mode": "PAPER",  # global gate unchanged
            "real_read_only_operator": True,
            "order_mutation_enabled": False,
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "session_real_enabled": self._session_enabled,
            "risk_profile_id": self._confirmed_risk_profile_id,
            "risk_confirmed_at": self._confirmed_risk_at,
            "risk_confirmation_present": bool(self._confirmed_risk_fingerprint),
            "blocked_reasons": blocked_reasons,
            "last_refuse_reason": self._last_refuse_reason,
            "prerequisites": self._last_prereq_observation,
            "runtime": runtime_status,
            "broker_connection_state": runtime_status.get("broker_connection_state"),
            "last_successful_reconciliation_at": runtime_status.get(
                "last_successful_reconciliation_at"
            ),
            "reconciliation_status": runtime_status.get("reconciliation_status"),
            "open_broker_order_count": runtime_status.get("open_broker_order_count"),
            "broker_position_count": runtime_status.get("broker_position_count"),
            "unresolved_discrepancy_count": runtime_status.get(
                "unresolved_discrepancy_count"
            ),
            "real_execution_gate_status": runtime_status.get("real_execution_gate_status"),
            "ready": bool(runtime_status.get("ready")),
            "started": bool(runtime_status.get("started")),
            "notes_tail": list(self._notes[-5:]),
        }
        return payload

    def status(self) -> dict[str, Any]:
        with self._lock:
            # Refresh prerequisite observation for display when idle/enabled.
            try:
                self.observe_prerequisites()
            except Exception:  # noqa: BLE001
                pass
            payload = self._status_unlocked()
            self._last_status_snapshot = payload
            return payload

    @classmethod
    def reset_active_for_tests(cls) -> None:
        """Clear process-level singleton (tests only)."""
        cls._active = None
