"""Local NIFTY live-data PAPER application controller (M16.3).

Owns one ContinuousSession via the existing M16.1 harness. Provides START /
PAUSE / RESUME / STOP against the authoritative runtime. Does not place broker
orders, load secrets, or invent market data.

Offline tests inject mocked provider factories. Production uses
``production_live_paper_factories`` only when explicitly composed with owner
JSON inputs — never as a silent synthetic fallback.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from src.desk_ops.continuous import (
    PAUSED,
    RUNNING,
    STOPPED,
    STOPPING,
    clear_control_signals,
    clear_pause_signal,
    pause_signal_path,
    stop_signal_path,
    write_pause_signal,
    write_stop_signal,
)
from src.desk_ops.live_paper_harness import (
    LivePaperOperatorHarness,
    build_harness,
)
from src.desk_ops.live_paper_provider import (
    LivePaperComposeContext,
    LivePaperComposeError,
    LivePaperProviderFactories,
    compose_live_paper_bundle,
    production_live_paper_factories,
)
from src.desk_ops.live_paper_runtime import LivePaperAssemblyError, validate_paper_live_config
from src.desk_ops.monitoring import build_dashboard
from src.desk_ops.owner_inputs import (
    OwnerInputError,
    load_active_risk_profile,
    load_completed_bars_json,
    load_desk_config_json,
    load_desk_config_payload,
    load_manual_stop_json,
    load_target_json,
    missing_owner_paths,
    save_desk_config_json,
)
from src.desk_ops.risk_profile import (
    RiskProfileError,
    empty_risk_editor_schema,
    fingerprint_profile,
    validate_profile_dict,
)
from src.desk_ops.paper_lifecycle import lifecycle_snapshot
from src.market_data.data_policy import KITE_DATA_IN_SIMULATION_ENABLED, KITE_PAPER_PROHIBITED
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository

APP_IDLE = "IDLE"
APP_RUNNING = "RUNNING"
APP_PAUSED = "PAUSED"
APP_STOPPING = "STOPPING"
APP_STOPPED = "STOPPED"
APP_REFUSED = "REFUSED"
APP_FAILED = "FAILED"

_MAX_ACTIVITY = 200


class LivePaperAppError(ValueError):
    """Operator-facing application error."""


def _admission_reason(controller_admits: bool, controller_state: str | None, runtime: Any,
                      options_allowed: bool, options_market: dict[str, Any] | None,
                      feed_health: dict[str, Any] | None) -> str | None:
    """First reason new PAPER entries are blocked, for operators. None when admission is open."""
    if feed_health is not None and feed_health.get("admissible") is not True:
        return (f"feed {feed_health.get('state')} {feed_health.get('reason_code')}: "
                f"{feed_health.get('detail')}")
    if not controller_admits:
        return f"session {controller_state}: admissions paused"
    if runtime.state != "TRADING":
        failures = getattr(runtime, "_last_gate_failures", None) or []
        blockers = list(runtime.config.admission_blockers()) + list(failures)
        return f"desk {runtime.state}: " + ("; ".join(blockers) or "health gates not passed")
    if not options_allowed:
        om = options_market or {}
        return f"options market {om.get('reason_code') or 'blocked'}"
    return None


def _supervised_collector_liveness() -> Callable[[], bool]:
    """Read-only collector liveness from the supervisor lock (never starts or stops anything)."""
    from src.execution.collector_liveness import CollectorLivenessProbe

    return CollectorLivenessProbe().process_alive


@dataclass
class LivePaperAppPaths:
    """Non-secret operator file paths."""

    journal: Path
    desk_config: Path | None = None
    completed_bars: Path | None = None
    manual_stop: Path | None = None
    target: Path | None = None
    collector_status_log: Path | None = None


@dataclass
class LivePaperApplication:
    """In-process operator application over the existing continuous PAPER runtime."""

    paths: LivePaperAppPaths
    factories: LivePaperProviderFactories | None = None
    clock_start: datetime | None = None
    session_end: datetime | None = None
    confirm_live_market_data_paper: bool = False
    connect_on_start: bool = False  # must stay False unless separately approved
    sleeper: Callable[[timedelta], None] | None = field(default=None, repr=False)
    audit_store: Any | None = field(default=None, repr=False)
    # Collector process liveness for the production compose path; default: supervisor lock probe.
    process_alive: Callable[[], bool] | None = field(default=None, repr=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _app_state: str = field(default=APP_IDLE, init=False)
    _reason: str | None = field(default=None, init=False)
    _harness: LivePaperOperatorHarness | None = field(default=None, init=False, repr=False)
    _assembly: Any | None = field(default=None, init=False, repr=False)
    _repo: SqliteOptionsPaperRepository | None = field(default=None, init=False, repr=False)
    _thread: threading.Thread | None = field(default=None, init=False, repr=False)
    _stop_loop: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _activity: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=_MAX_ACTIVITY), init=False)
    _last_trace: Any | None = field(default=None, init=False, repr=False)
    _last_exit: Any | None = field(default=None, init=False, repr=False)
    _last_eval_at: datetime | None = field(default=None, init=False)
    _started_at: datetime | None = field(default=None, init=False)
    _missing: list[str] = field(default_factory=list, init=False)
    # M16.6 explicit session risk confirmation (not the same as JSON owner_approved alone).
    _confirmed_risk_fingerprint: str | None = field(default=None, init=False)
    _confirmed_risk_at: str | None = field(default=None, init=False)
    _confirmed_risk_profile_id: str | None = field(default=None, init=False)

    def _get_audit_store(self) -> Any:
        if self.audit_store is not None:
            return self.audit_store
        from src.compliance.audit_trail import AuditTrailStore, default_audit_db_path

        self.audit_store = AuditTrailStore(default_audit_db_path(self.paths.journal))
        return self.audit_store

    def _note(self, kind: str, detail: str) -> None:
        self._activity.appendleft(
            {
                "at": datetime.now().astimezone().isoformat(),
                "kind": kind,
                "detail": detail,
            }
        )

    @property
    def app_state(self) -> str:
        return self._app_state

    @property
    def reason(self) -> str | None:
        return self._reason

    def prerequisite_gaps(self) -> list[str]:
        if self.factories is not None:
            # Mocked/test factories: only journal is mandatory for start wiring.
            gaps = []
            if self.paths.journal is None:
                gaps.append("paper_journal")
            return gaps
        return missing_owner_paths(
            desk_config=self.paths.desk_config,
            completed_bars=self.paths.completed_bars,
            manual_stop=self.paths.manual_stop,
            collector_status_log=self.paths.collector_status_log,
            require_stop=True,
        )

    def get_risk_profile(self) -> dict[str, Any]:
        """Return active risk profile for UI, or empty schema without inventing money values."""
        with self._lock:
            if self.paths.desk_config is None:
                out = empty_risk_editor_schema()
                out["confirmation"] = self._confirmation_view(None)
                return out
            try:
                profile = load_active_risk_profile(self.paths.desk_config)
            except OwnerInputError as error:
                # Offer raw editable payload when present, still without defaults.
                try:
                    raw = load_desk_config_payload(self.paths.desk_config)
                    _config, errors = validate_profile_dict(raw)
                    out = empty_risk_editor_schema()
                    # Surface only keys the owner already provided (may be incomplete).
                    for key in (
                        "risk_settings",
                        "risk_bounds",
                        "cost_per_lot",
                        "stop_freshness_seconds",
                        "max_underlying_age_seconds",
                        "max_quote_age_seconds",
                        "max_collector_evidence_age_seconds",
                        "environment",
                        "owner_approved",
                        "risk_profile_id",
                        "risk_profile_approved_at",
                    ):
                        if key in raw:
                            out[key] = raw[key]
                    out["complete"] = False
                    out["active"] = False
                    out["validation_errors"] = errors or [str(error)]
                    out["fingerprint"] = None
                    out["confirmation"] = self._confirmation_view(None)
                    return out
                except OwnerInputError:
                    out = empty_risk_editor_schema()
                    out["validation_errors"] = [str(error)]
                    out["confirmation"] = self._confirmation_view(None)
                    return out
            profile["confirmation"] = self._confirmation_view(profile.get("fingerprint"))
            return profile

    def _confirmation_view(self, current_fingerprint: str | None) -> dict[str, Any]:
        matches = (
            self._confirmed_risk_fingerprint is not None
            and current_fingerprint is not None
            and self._confirmed_risk_fingerprint == current_fingerprint
        )
        return {
            "confirmed": bool(matches),
            "confirmed_at": self._confirmed_risk_at,
            "confirmed_risk_profile_id": self._confirmed_risk_profile_id,
            "stale": bool(
                self._confirmed_risk_fingerprint
                and current_fingerprint
                and self._confirmed_risk_fingerprint != current_fingerprint
            ),
        }

    def save_risk_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Validate and persist owner risk settings. Affects future admissions only."""
        with self._lock:
            if self.paths.desk_config is None:
                raise LivePaperAppError("risk_save_refused: desk_config path missing")
            if self._app_state == APP_RUNNING:
                raise LivePaperAppError(
                    "risk_save_refused: pause_required_before_risk_change"
                )
            if self._app_state == APP_STOPPING:
                raise LivePaperAppError("risk_save_refused: application_stopping")
            try:
                saved = save_desk_config_json(self.paths.desk_config, profile, activate=True)
            except (OwnerInputError, RiskProfileError) as error:
                raise LivePaperAppError(f"risk_save_refused:{error}") from error

            # Invalidate prior START confirmation — profile changed.
            self._confirmed_risk_fingerprint = None
            self._confirmed_risk_at = None
            self._confirmed_risk_profile_id = None

            # If paused with a live runtime, replace config for future admits only.
            if self._app_state == APP_PAUSED and self._assembly is not None:
                new_config = load_desk_config_json(self.paths.desk_config)
                self._assembly.runtime.config = new_config
                if self._harness is not None and getattr(self._harness, "config", None) is not None:
                    try:
                        self._harness.config = new_config
                    except Exception:  # noqa: BLE001
                        pass
                self._note(
                    "risk_profile_applied",
                    f"future_admissions_only profile={saved.get('risk_profile_id')}",
                )
            else:
                self._note("risk_profile_saved", f"profile={saved.get('risk_profile_id')}")
            saved["confirmation"] = self._confirmation_view(saved.get("fingerprint"))
            self._get_audit_store().append_event(
                event_type="CONFIGURATION_CHANGE",
                source="live_paper_app",
                actor="OWNER",
                correlation_id=str(saved.get("risk_profile_id") or "risk-config"),
                payload={
                    "action": "save_risk_profile",
                    "risk_profile_id": saved.get("risk_profile_id"),
                    "fingerprint": saved.get("fingerprint"),
                },
            )
            return saved

    def confirm_risk_profile(self) -> dict[str, Any]:
        """Explicit owner confirmation of the active risk profile before START."""
        with self._lock:
            if self.paths.desk_config is None and self.factories is None:
                raise LivePaperAppError("risk_confirm_refused: desk_config path missing")
            if self.factories is not None:
                # Test/mocked path: confirm synthetic complete config if provided via compose.
                # Still require an explicit call — do not treat JSON owner_approved as confirmation.
                raise LivePaperAppError(
                    "risk_confirm_refused: mocked_factory_apps_use_confirm_test_profile"
                )
            try:
                profile = load_active_risk_profile(self.paths.desk_config)
            except OwnerInputError as error:
                raise LivePaperAppError(f"risk_confirm_refused:{error}") from error
            fp = profile.get("fingerprint")
            if not fp:
                raise LivePaperAppError("risk_confirm_refused: fingerprint_missing")
            self._confirmed_risk_fingerprint = str(fp)
            self._confirmed_risk_at = datetime.now().astimezone().isoformat()
            self._confirmed_risk_profile_id = profile.get("risk_profile_id")
            self._note(
                "risk_profile_confirmed",
                f"profile={self._confirmed_risk_profile_id}",
            )
            profile["confirmation"] = self._confirmation_view(fp)
            self._get_audit_store().append_event(
                event_type="OPERATOR_APPROVAL",
                source="live_paper_app",
                actor="OWNER",
                correlation_id=str(self._confirmed_risk_profile_id or fp),
                payload={
                    "action": "confirm_risk_profile",
                    "risk_profile_id": self._confirmed_risk_profile_id,
                    "fingerprint": fp,
                },
            )
            return profile

    def confirm_test_risk_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        """Test helper: confirm an already-validated in-memory profile fingerprint."""
        with self._lock:
            _config, errors = validate_profile_dict(profile)
            if errors:
                raise LivePaperAppError("risk_confirm_refused:" + ";".join(errors))
            identified = dict(profile)
            if not identified.get("risk_profile_id"):
                from src.desk_ops.risk_profile import assign_profile_identity

                identified = assign_profile_identity(identified)
            fp = fingerprint_profile(identified)
            self._confirmed_risk_fingerprint = fp
            self._confirmed_risk_at = datetime.now().astimezone().isoformat()
            self._confirmed_risk_profile_id = identified.get("risk_profile_id")
            identified["fingerprint"] = fp
            identified["confirmation"] = self._confirmation_view(fp)
            return identified

    def start(self) -> dict[str, Any]:
        """Compose dependencies, preflight, and start the continuous PAPER runtime."""
        with self._lock:
            if self._app_state in (APP_RUNNING, APP_PAUSED, APP_STOPPING):
                raise LivePaperAppError("duplicate_start_refused: application already active")
            # Kite live data must not be used for paper trading; the confirm flag cannot override this.
            if not KITE_DATA_IN_SIMULATION_ENABLED:
                self._app_state = APP_REFUSED
                self._reason = KITE_PAPER_PROHIBITED
                self._note("startup_refused", self._reason)
                raise LivePaperAppError(self._reason)
            if not self.confirm_live_market_data_paper:
                self._app_state = APP_REFUSED
                self._reason = "confirm_live_market_data_paper_required"
                self._note("startup_refused", self._reason)
                raise LivePaperAppError(self._reason)
            if self.connect_on_start:
                self._app_state = APP_REFUSED
                self._reason = "transport_connect_not_enabled: keep connect_on_start=false"
                self._note("startup_refused", self._reason)
                raise LivePaperAppError(self._reason)

            # M16.6: when desk_config is present, require explicit confirmation before
            # other dependency gaps. owner_approved in JSON alone is not enough to START.
            desk_config_path = self.paths.desk_config
            if (
                self.factories is None
                and desk_config_path is not None
                and Path(desk_config_path).exists()
            ):
                try:
                    active = load_active_risk_profile(desk_config_path)
                except OwnerInputError as error:
                    self._app_state = APP_REFUSED
                    self._reason = f"risk_profile_invalid:{error}"
                    self._note("startup_refused", self._reason)
                    raise LivePaperAppError(self._reason) from error
                current_fp = active.get("fingerprint")
                if (
                    not self._confirmed_risk_fingerprint
                    or not current_fp
                    or self._confirmed_risk_fingerprint != current_fp
                ):
                    self._app_state = APP_REFUSED
                    self._reason = "risk_profile_confirmation_required"
                    self._note("startup_refused", self._reason)
                    raise LivePaperAppError(self._reason)

            gaps = self.prerequisite_gaps()
            self._missing = list(gaps)
            if gaps and self.factories is None:
                self._app_state = APP_REFUSED
                self._reason = "missing_dependencies:" + ",".join(gaps)
                self._note("startup_refused", self._reason)
                raise LivePaperAppError(self._reason)

            try:
                composed = self._compose()
                # Double-check runtime-loaded profile still matches confirmation.
                if self.factories is None:
                    from src.desk_ops.risk_profile import desk_config_to_profile_dict

                    runtime_profile = desk_config_to_profile_dict(composed.config)
                    runtime_profile["risk_profile_id"] = composed.config.risk_profile_id
                    runtime_profile["risk_profile_approved_at"] = composed.config.risk_profile_approved_at
                    runtime_fp = fingerprint_profile(runtime_profile)
                    if runtime_fp != self._confirmed_risk_fingerprint:
                        self._app_state = APP_REFUSED
                        self._reason = "risk_profile_changed_since_confirmation"
                        self._note("startup_refused", self._reason)
                        raise LivePaperAppError(self._reason)
                clock = self.clock_start or composed.bundle.clock_start
                harness = build_harness(composed.config, composed.bundle)
                report = harness.preflight(clock)
                if not report.ok:
                    self._app_state = APP_REFUSED
                    self._reason = report.reason or "preflight_failed"
                    self._note("preflight_failed", self._reason)
                    raise LivePaperAppError(self._reason)

                clear_control_signals(self.paths.journal)
                self._repo = SqliteOptionsPaperRepository(self.paths.journal)
                recovery = self._repo.open_session()
                assembly, started = harness.start(
                    journal=self._repo,
                    recovery=recovery,
                    now=clock,
                    stop_flag=lambda: stop_signal_path(self.paths.journal).exists(),
                    pause_flag=lambda: pause_signal_path(self.paths.journal).exists(),
                )
                self._harness = harness
                self._assembly = assembly
                self._started_at = clock
                self._app_state = APP_RUNNING
                self._reason = "started"
                self._note("startup", f"preflight_ok admissions_ready={started.admissions_ready}")
                self._stop_loop.clear()
                self._thread = threading.Thread(
                    target=self._run_loop,
                    name="live-paper-continuous",
                    daemon=True,
                )
                self._thread.start()
                return self.snapshot()
            except (LivePaperAppError, LivePaperComposeError, LivePaperAssemblyError, OwnerInputError) as error:
                self._app_state = APP_REFUSED
                self._reason = str(error)
                self._note("startup_refused", self._reason)
                self._cleanup_partial()
                raise LivePaperAppError(str(error)) from error
            except Exception as error:  # noqa: BLE001 - class name only in reason
                self._app_state = APP_FAILED
                self._reason = f"startup_failed:{type(error).__name__}"
                self._note("startup_failed", self._reason)
                self._cleanup_partial()
                raise LivePaperAppError(self._reason) from error

    def _compose(self):
        clock = self.clock_start
        if clock is None or clock.tzinfo is None:
            from src.market_data.session import IST

            clock = datetime.now(IST)
            self.clock_start = clock
        if self.session_end is None:
            # Continuous session horizon (~NIFTY cash session length). Stop still operator-driven.
            self.session_end = clock + timedelta(hours=6)

        if self.factories is not None:
            ctx = LivePaperComposeContext(
                clock_start=clock,
                session_end=self.session_end,
            )
            return compose_live_paper_bundle(ctx, self.factories)

        config = load_desk_config_json(self.paths.desk_config)  # type: ignore[arg-type]
        validate_paper_live_config(config)
        if os.environ.get("NIFTY_OPS_DSN", "").strip():
            from src.desk_ops.ops_bars_reader import (
                normalize_underlying_bars_for_analysis,
                read_ops_completed_bars,
            )

            bars_res = read_ops_completed_bars(timeframe="5m", limit=240, now=clock)
            if not bars_res.bars:
                raise LivePaperAppError(
                    f"postgres_completed_bars_unavailable:{bars_res.error or bars_res.freshness}"
                )
            bars = normalize_underlying_bars_for_analysis(bars_res.bars)
        else:
            bars = load_completed_bars_json(self.paths.completed_bars)  # type: ignore[arg-type]
        stop = load_manual_stop_json(self.paths.manual_stop)  # type: ignore[arg-type]
        target = load_target_json(self.paths.target)
        ctx = LivePaperComposeContext(
            clock_start=clock,
            config=config,
            collector_status_log=self.paths.collector_status_log,
            process_alive=self.process_alive or _supervised_collector_liveness(),
            stop=stop,
            target=target,
            session_end=self.session_end,
            completed_bars=bars,
        )
        # Reconciliation comes from the collector's own status records (no assumed catch-up);
        # the M2 feed gate reads the same collector source.
        factories = production_live_paper_factories()
        return compose_live_paper_bundle(ctx, factories)

    def _run_loop(self) -> None:
        sleeper = self.sleeper or (lambda delta: time.sleep(min(0.05, max(0.0, delta.total_seconds()))))
        assembly = self._assembly
        if assembly is None:
            return
        controller = assembly.controller
        try:
            while not self._stop_loop.is_set():
                if controller.state in (STOPPING, STOPPED, "FAILED"):
                    break
                if self.session_end is not None and controller.clock.now() > self.session_end:
                    controller.request_stop(reason="session_end")
                    break
                step = None
                try:
                    with self._lock:
                        if controller.state in (RUNNING, PAUSED, "DEGRADED"):
                            step = controller.step()
                except Exception as error:  # noqa: BLE001
                    self._note("loop_error", type(error).__name__)
                    try:
                        controller.fail(reason=f"loop_error:{type(error).__name__}")
                    except Exception:  # noqa: BLE001
                        pass
                    break
                if step is not None:
                    self._last_eval_at = step.at
                    if step.trace_status is not None:
                        self._last_trace = type(
                            "TraceView",
                            (),
                            {
                                "status": step.trace_status,
                                "reason_code": step.trace_reason,
                                "selected_symbol": None,
                                "bias": None,
                                "reason_detail": step.trace_reason,
                            },
                        )()
                        self._note(
                            "evaluation",
                            f"status={step.trace_status} reason={step.trace_reason or 'none'}",
                        )
                    if step.exit_reason is not None:
                        self._last_exit = type(
                            "ExitView",
                            (),
                            {
                                "exit_reason": step.exit_reason,
                                "net_pnl": None,
                            },
                        )()
                        self._note("paper_exit", f"reason={step.exit_reason}")
                    if step.premium is not None:
                        assembly.note_live_quote_reached()
                with self._lock:
                    if controller.state == PAUSED:
                        self._app_state = APP_PAUSED
                    elif controller.state == RUNNING:
                        self._app_state = APP_RUNNING
                    elif controller.state == STOPPING:
                        self._app_state = APP_STOPPING
                sleeper(controller.clock.step)
        finally:
            with self._lock:
                if self._app_state not in (APP_STOPPED, APP_REFUSED):
                    self._app_state = APP_STOPPING
            self._note("loop_exit", f"controller={controller.state}")

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if self._assembly is None:
                raise LivePaperAppError("pause_refused: runtime not started")
            write_pause_signal(self.paths.journal)
            try:
                if self._assembly.controller.state == RUNNING:
                    self._assembly.controller.pause(reason="operator_pause")
            except Exception as error:  # noqa: BLE001
                raise LivePaperAppError(f"pause_failed:{type(error).__name__}") from error
            self._app_state = APP_PAUSED
            self._reason = "operator_pause"
            self._note("pause", "new admissions blocked; open positions continue marking")
            return self.snapshot()

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if self._assembly is None:
                raise LivePaperAppError("resume_refused: runtime not started")
            clear_pause_signal(self.paths.journal)
            controller = self._assembly.controller
            runtime = self._assembly.runtime
            # Revalidate options gate before allowing admits via RUNNING.
            now = controller.clock.now()
            options_ok = True
            detail = "ok"
            assess = getattr(runtime.options, "assess", None)
            if callable(assess):
                try:
                    assessment = assess(now)
                    options_ok = bool(getattr(assessment, "allowed", False))
                    detail = getattr(assessment, "reason_code", None) or detail
                except Exception as error:  # noqa: BLE001
                    options_ok = False
                    detail = type(error).__name__
            if options_ok and runtime.feed_health is not None:
                # M2: an unhealthy feed keeps the session paused. HEALTHY awaiting recovery
                # confirmation may resume; the runtime feed gate still blocks entries until confirmed.
                try:
                    feed = runtime.feed_health.assess(
                        now, max_evidence_age_seconds=runtime.config.max_collector_evidence_age_seconds)
                    feed_state, feed_code = feed.state, feed.reason_code
                except Exception as error:  # noqa: BLE001
                    feed_state, feed_code = "UNKNOWN", type(error).__name__
                if feed_state != "HEALTHY":
                    self._note("resume_blocked", f"feed_health:{feed_state}:{feed_code}")
                    if controller.state == RUNNING:
                        controller.pause(reason=f"resume_blocked:feed_{feed_state}")
                    self._app_state = APP_PAUSED
                    self._reason = f"resume_blocked:feed_{feed_state}:{feed_code}"
                    return self.snapshot()
            if not options_ok:
                self._note("resume_blocked", f"options_gate:{detail}")
                # Remain PAUSED — do not restore admissions on reconnect alone.
                if controller.state == RUNNING:
                    controller.pause(reason=f"resume_blocked:{detail}")
                self._app_state = APP_PAUSED
                self._reason = f"resume_blocked:{detail}"
                return self.snapshot()
            try:
                if controller.state == PAUSED:
                    controller.resume(reason="operator_resume")
                elif controller.state == "DEGRADED":
                    controller.resume(reason="operator_resume")
            except Exception as error:  # noqa: BLE001
                raise LivePaperAppError(f"resume_failed:{type(error).__name__}") from error
            self._app_state = APP_RUNNING
            self._reason = "operator_resume"
            self._note("resume", "admissions subject to runtime TRADING + gates")
            return self.snapshot()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if self._assembly is None and self._app_state in (APP_IDLE, APP_STOPPED, APP_REFUSED):
                self._app_state = APP_STOPPED
                self._reason = "already_stopped"
                return self.snapshot()
            self._app_state = APP_STOPPING
            self._reason = "operator_stop"
            self._note("stop", "blocking admissions; preserving open PAPER positions")
            write_stop_signal(self.paths.journal)
            self._stop_loop.set()
            if self._assembly is not None:
                try:
                    self._assembly.controller.request_stop(reason="operator_stop")
                except Exception:  # noqa: BLE001
                    pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        with self._lock:
            if self._harness is not None:
                try:
                    self._harness.shutdown(crashed=False)
                except Exception:  # noqa: BLE001
                    pass
            clear_control_signals(self.paths.journal)
            self._assembly = None
            self._harness = None
            self._repo = None
            self._thread = None
            self._app_state = APP_STOPPED
            self._reason = "shutdown_complete"
            self._note("shutdown", "ownership released; orders_placed=0")
            self._get_audit_store().append_event(
                event_type="DEPLOYMENT_LIFECYCLE",
                source="live_paper_app",
                actor="OWNER",
                correlation_id="paper-session-stop",
                payload={"action": "stop", "reason": self._reason},
            )
            return self.snapshot()

    def _cleanup_partial(self) -> None:
        try:
            if self._harness is not None:
                self._harness.shutdown(crashed=True)
        except Exception:  # noqa: BLE001
            pass
        self._harness = None
        self._assembly = None
        if self._repo is not None:
            try:
                self._repo.close()
            except Exception:  # noqa: BLE001
                pass
        self._repo = None
        clear_control_signals(self.paths.journal)

    def snapshot(self) -> dict[str, Any]:
        """Authoritative UI snapshot. Never fabricates live analysis."""
        with self._lock:
            assembly = self._assembly
            now = None
            controller_state = None
            runtime_state = None
            admits = False
            live_quotes = False
            board = None
            life = None
            underlying = None
            options_market = None
            open_position = None
            closed_trades: list[dict[str, Any]] = []
            candidates: list[dict[str, Any]] = []
            realised = None
            unrealised = None
            trades_today = None
            alerts: list[dict[str, Any]] = []
            feed_health = None
            admission_reason = f"app {self._app_state}: no running PAPER session"

            if assembly is not None:
                controller = assembly.controller
                runtime = assembly.runtime
                now = controller.clock.now()
                controller_state = controller.state
                runtime_state = runtime.state
                live_quotes = bool(controller.live_quotes_reached_paper)
                try:
                    board = build_dashboard(runtime, now)
                    alerts = [
                        {"severity": a.severity, "code": a.code, "detail": a.detail}
                        for a in board.alerts
                    ]
                except Exception as error:  # noqa: BLE001
                    alerts = [{"severity": "WARNING", "code": "DASHBOARD_ERROR", "detail": type(error).__name__}]
                try:
                    life = lifecycle_snapshot(
                        runtime, last_trace=self._last_trace, last_exit=self._last_exit
                    )
                except Exception as error:  # noqa: BLE001
                    life = None
                    alerts.append(
                        {
                            "severity": "WARNING",
                            "code": "LIFECYCLE_SNAPSHOT_ERROR",
                            "detail": type(error).__name__,
                        }
                    )
                try:
                    u_status = runtime.underlying.status(now)
                    bars = runtime.underlying.latest_bars(now, 1)
                    last_bar = bars[-1] if bars else None
                    underlying = {
                        "state": u_status.state,
                        "detail": u_status.detail,
                        "last_close": None if last_bar is None else str(last_bar.close),
                        "last_bar_at": None if last_bar is None else last_bar.timestamp.isoformat(),
                        "source": None if last_bar is None else last_bar.source,
                    }
                except Exception as error:  # noqa: BLE001
                    underlying = {"state": "UNKNOWN", "detail": type(error).__name__}
                options_market = runtime.last_options_market_status()
                if options_market is None:
                    assess = getattr(runtime.options, "assess", None)
                    if callable(assess):
                        try:
                            assessment = assess(now)
                            to_dict = getattr(assessment, "to_status_dict", None)
                            options_market = (
                                to_dict() if callable(to_dict) else {"allowed": bool(assessment.allowed)}
                            )
                        except Exception:  # noqa: BLE001
                            options_market = {"allowed": False, "reason_code": "ASSESS_FAILED"}
                options_allowed = True if options_market is None else bool(options_market.get("allowed"))
                feed_health = runtime.feed_health_status()
                feed_allowed = feed_health is None or feed_health.get("admissible") is True
                admits = bool(
                    controller.admits_allowed
                    and runtime.state == "TRADING"
                    and options_allowed
                    and feed_allowed
                )
                admission_reason = _admission_reason(
                    controller.admits_allowed, controller.state, runtime, options_allowed,
                    options_market, feed_health)
                if feed_health is not None and feed_health.get("open_position_warning"):
                    alerts.append({"severity": "WARNING", "code": "FEED_UNHEALTHY_OPEN_POSITION",
                                   "detail": feed_health["open_position_warning"]})
                open_pos = runtime.ledger.open
                if open_pos is not None:
                    mark = None
                    try:
                        obs = runtime.options
                        # Prefer live feed contract premium when available.
                        latest = getattr(getattr(assembly, "observation_source", None), "live_feed", None)
                        feed = latest or getattr(runtime, "options", None)
                        raw = getattr(feed, "live_feed", feed)
                        getter = getattr(raw, "latest_valid_observation", None)
                        if callable(getter):
                            quote = getter(now, tradingsymbol=open_pos.symbol)
                            if quote is not None:
                                mark = getattr(quote, "premium", None) or getattr(quote, "last_price", None)
                    except Exception:  # noqa: BLE001
                        mark = None
                    try:
                        unrealised = (
                            None if mark is None else runtime.ledger.unrealised_pnl(mark)
                        )
                    except Exception:  # noqa: BLE001
                        unrealised = None
                    open_position = {
                        "trade_id": open_pos.trade_id,
                        "symbol": open_pos.symbol,
                        "option_type": open_pos.option_type,
                        "quantity": open_pos.quantity,
                        "lots": open_pos.lots,
                        "entry_premium": str(open_pos.entry_premium),
                        "current_premium": None if mark is None else str(mark),
                        "stop_premium": str(open_pos.stop_premium),
                        "target_premium": None
                        if open_pos.target_premium is None
                        else str(open_pos.target_premium),
                        "entry_time": open_pos.entry_time.isoformat(),
                        "unrealised_pnl": None if unrealised is None else str(unrealised),
                    }
                trades_today = runtime.ledger.trades_today
                try:
                    for trade in runtime.ledger.repo.list_trades():
                        if trade.get("status") == "CLOSED":
                            closed_trades.append(
                                {
                                    "trade_id": trade.get("trade_id"),
                                    "symbol": trade.get("symbol"),
                                    "quantity": trade.get("quantity"),
                                    "entry_premium": str(trade.get("entry_premium")),
                                    "exit_premium": str(trade.get("exit_premium")),
                                    "net_pnl": str(trade.get("net_pnl")),
                                    "exit_reason": trade.get("exit_reason"),
                                    "entry_time": trade.get("entry_time"),
                                    "exit_time": trade.get("exit_time"),
                                }
                            )
                            if trade.get("net_pnl") is not None:
                                realised = (realised or Decimal("0")) + Decimal(str(trade["net_pnl"]))
                except Exception:  # noqa: BLE001
                    pass
                try:
                    for cand in runtime.ledger.repo.list_candidates()[-20:]:
                        candidates.append(
                            {
                                "trace_id": cand.get("trace_id"),
                                "status": cand.get("status"),
                                "reason_code": cand.get("reason_code"),
                                "reason_detail": cand.get("reason_detail"),
                                "selected_symbol": cand.get("selected_symbol"),
                                "bias": cand.get("bias"),
                                "sizing_reason": cand.get("sizing_reason"),
                            }
                        )
                except Exception:  # noqa: BLE001
                    pass

            signal = None
            if self._last_trace is not None:
                signal = {
                    "status": getattr(self._last_trace, "status", None),
                    "reason_code": getattr(self._last_trace, "reason_code", None),
                    "reason_detail": getattr(self._last_trace, "reason_detail", None),
                    "selected_symbol": getattr(self._last_trace, "selected_symbol", None),
                    "bias": getattr(self._last_trace, "bias", None),
                    "evaluated_at": None if self._last_eval_at is None else self._last_eval_at.isoformat(),
                }

            return {
                "app_state": self._app_state,
                "reason": self._reason,
                "execution_mode": "PAPER",
                "broker_execution": "disabled",
                "orders_placed": 0,
                "confirm_live_market_data_paper": self.confirm_live_market_data_paper,
                "connect_on_start": self.connect_on_start,
                "missing_dependencies": list(self._missing),
                "controller_state": controller_state,
                "runtime_state": runtime_state,
                "admits_allowed": admits,
                "paper_admission": {
                    "state": "ALLOWED" if admits else "BLOCKED",
                    "reason": None if admits else admission_reason,
                },
                "feed_health": feed_health,
                "live_quotes_reached_paper": live_quotes,
                "as_of": None if now is None else now.isoformat(),
                "started_at": None if self._started_at is None else self._started_at.isoformat(),
                "last_evaluation_at": None if self._last_eval_at is None else self._last_eval_at.isoformat(),
                "underlying": underlying,
                "options_market": options_market,
                "dashboard": None
                if board is None
                else {
                    "overall": board.overall,
                    "mode": board.mode,
                    "underlying_state": board.underlying_state,
                    "options_state": board.options_state,
                    "trades_today": board.trades_today,
                    "daily_loss": None if board.daily_loss is None else str(board.daily_loss),
                    "open_position": board.open_position,
                    "collector": board.collector.state,
                    "reconciliation": board.reconciliation.state,
                },
                "lifecycle": None
                if life is None
                else {
                    "phase": life.phase,
                    "open_trade_id": life.open_trade_id,
                    "open_symbol": life.open_symbol,
                    "last_trace_status": life.last_trace_status,
                    "last_trace_reason": life.last_trace_reason,
                    "options_market_allowed": life.options_market_allowed,
                    "options_market_reason": life.options_market_reason,
                },
                "open_position": open_position,
                "closed_trades": closed_trades[-20:],
                "candidates": candidates,
                "trade_signal": signal,
                "pnl": {
                    "realised": None if realised is None else str(realised),
                    "unrealised": None if unrealised is None else str(unrealised),
                    "trades_today": trades_today,
                },
                "alerts": alerts,
                "activity": list(self._activity)[:50],
                "journal": str(self.paths.journal),
                "risk_confirmation": {
                    "confirmed": self._confirmed_risk_fingerprint is not None,
                    "confirmed_at": self._confirmed_risk_at,
                    "confirmed_risk_profile_id": self._confirmed_risk_profile_id,
                },
                "active_risk_profile_id": (
                    None
                    if assembly is None
                    else getattr(assembly.runtime.config, "risk_profile_id", None)
                ),
            }
