"""Integrated REAL read-only desk host (R1.6).

Binds genuine feed, collector-liveness, risk and broker-read components into
``RealReadOnlyOperator``. Supervises sustained read-only operation.

Does not implement broker order execution. Does not auto-enable REAL.
Does not start/stop the independent collector. Does not open live Kite
connections unless an injected deferred ``connect`` is explicitly invoked by
the operator outside this host's default path.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from src.execution.broker_read import BrokerReadPort
from src.execution.collector_liveness import CollectorLivenessProbe
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.kite_read_provider import AuthenticatedKiteClientProvider
from src.execution.real_operator import (
    RealOperatorError,
    RealOperatorHealthBindings,
    RealOperatorPaths,
    RealReadOnlyOperator,
)
from src.execution.real_readonly_feed_bindings import (
    FeedBindingError,
    RealReadOnlyFeedBundle,
    compose_feed_bundle,
)
from src.execution.reconciliation_schedule import (
    ReconciliationSchedulePolicy,
    real_schedule_policy,
)
from src.monitoring.paper_collector_supervision import DEFAULT_COLLECTOR_LOCK_PATH

HOST_IDLE = "IDLE"
HOST_RUNNING = "RUNNING"
HOST_STOPPING = "STOPPING"
HOST_STOPPED = "STOPPED"
HOST_REFUSED = "REFUSED"


class RealDeskHostError(RuntimeError):
    """Desk host refused an action (fail closed)."""


@dataclass
class RealReadOnlyDeskHostPaths:
    ledger: Path
    desk_config: Path | None = None
    collector_status_log: Path | None = None
    collector_lock_path: Path | None = None


@dataclass
class RealReadOnlyDeskHost:
    """Supervises one RealReadOnlyOperator with genuine health bindings."""

    paths: RealReadOnlyDeskHostPaths
    feed_bundle: RealReadOnlyFeedBundle | None = None
    broker_read: BrokerReadPort | None = None
    provider: AuthenticatedKiteClientProvider | None = None
    schedule: ReconciliationSchedulePolicy | None = None
    allow_production_kite_read: bool = False
    # When True, host may call feed_bundle.connect once after explicit enable+confirm.
    # Default False — no automatic transport connect.
    allow_explicit_feed_connect: bool = False

    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _host_state: str = field(default=HOST_IDLE, init=False)
    _operator: RealReadOnlyOperator | None = field(default=None, init=False, repr=False)
    _liveness: CollectorLivenessProbe | None = field(default=None, init=False, repr=False)
    _last_refuse: str | None = field(default=None, init=False)
    _feed_connected: bool = field(default=False, init=False)
    _notes: list[dict[str, str]] = field(default_factory=list, init=False)

    _active: ClassVar[RealReadOnlyDeskHost | None] = None

    def __post_init__(self) -> None:
        self.paths = RealReadOnlyDeskHostPaths(
            ledger=Path(self.paths.ledger),
            desk_config=(
                None if self.paths.desk_config is None else Path(self.paths.desk_config)
            ),
            collector_status_log=(
                None
                if self.paths.collector_status_log is None
                else Path(self.paths.collector_status_log)
            ),
            collector_lock_path=(
                None
                if self.paths.collector_lock_path is None
                else Path(self.paths.collector_lock_path)
            ),
        )
        if self.schedule is None:
            self.schedule = real_schedule_policy(periodic_interval_seconds=30)
        for forbidden in ("place_order", "modify_order", "cancel_order", "submit_order"):
            if hasattr(self, forbidden) and callable(getattr(self, forbidden)):
                raise RealDeskHostError(f"forbidden_order_api_surface:{forbidden}")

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

    @property
    def operator(self) -> RealReadOnlyOperator | None:
        return self._operator

    def _ensure_liveness_probe(self) -> CollectorLivenessProbe:
        if self.feed_bundle is not None:
            return self.feed_bundle.liveness_probe
        if self._liveness is None:
            lock = self.paths.collector_lock_path or DEFAULT_COLLECTOR_LOCK_PATH
            self._liveness = CollectorLivenessProbe(lock)
        return self._liveness

    def bind_feed_bundle(self, bundle: RealReadOnlyFeedBundle) -> None:
        """Attach a pre-composed genuine feed bundle (preferred production path)."""
        with self._lock:
            if self._host_state == HOST_RUNNING:
                raise RealDeskHostError("cannot_rebind_feeds_while_running")
            if bundle is None:
                raise RealDeskHostError("feed_bundle_required")
            self.feed_bundle = bundle
            self._liveness = bundle.liveness_probe
            self._note("feeds_bound", bundle.detail or "ok")

    def compose_bindings_from_sources(
        self,
        *,
        underlying_feed: Any,
        options_feed: Any,
        liveness_probe: CollectorLivenessProbe | None = None,
        max_collector_evidence_age_seconds: int | None = None,
        options_session: Any | None = None,
        connect: Any | None = None,
    ) -> RealReadOnlyFeedBundle:
        """Compose bindings from genuine injected sources. No automatic connect."""
        if self.paths.collector_status_log is None:
            raise RealDeskHostError("collector_status_log_required")
        probe = liveness_probe or CollectorLivenessProbe(
            self.paths.collector_lock_path or DEFAULT_COLLECTOR_LOCK_PATH
        )
        try:
            bundle = compose_feed_bundle(
                underlying_feed=underlying_feed,
                options_feed=options_feed,
                collector_status_log=self.paths.collector_status_log,
                liveness_probe=probe,
                max_collector_evidence_age_seconds=max_collector_evidence_age_seconds,
                options_session=options_session,
                connect=connect,
            )
        except FeedBindingError as error:
            raise RealDeskHostError(str(error)) from error
        self.bind_feed_bundle(bundle)
        return bundle

    def _build_operator(self) -> RealReadOnlyOperator:
        if self.feed_bundle is None:
            raise RealDeskHostError("feed_bundle_required: bind genuine feeds before start")
        health = self.feed_bundle.as_health_bindings()
        return RealReadOnlyOperator(
            paths=RealOperatorPaths(
                ledger=self.paths.ledger,
                desk_config=self.paths.desk_config,
                collector_status_log=self.paths.collector_status_log,
            ),
            health=health,
            broker_read=self.broker_read,
            provider=self.provider,
            schedule=self.schedule,
            allow_production_kite_read=self.allow_production_kite_read,
        )

    def confirm_risk_profile(self) -> dict[str, Any]:
        with self._lock:
            if self._operator is None:
                self._operator = self._build_operator()
            return self._operator.confirm_risk_profile()

    def enable_session(self, *, explicit: bool) -> dict[str, Any]:
        with self._lock:
            if not explicit:
                raise RealDeskHostError("session_enablement_requires_explicit_true")
            if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
                raise RealDeskHostError("refused:order_mutation_gate_must_remain_disabled")
            if self._operator is None:
                self._operator = self._build_operator()
            return self._operator.enable_session(explicit=True)

    def start(
        self,
        *,
        now: datetime | None = None,
        after_restart: bool = False,
        connect_feeds: bool = False,
    ) -> dict[str, Any]:
        """Start supervised read-only runtime. Does not auto-connect feeds."""
        with self._lock:
            if RealReadOnlyDeskHost._active is not None and RealReadOnlyDeskHost._active is not self:
                raise RealDeskHostError("duplicate_real_desk_host_refused")
            if self._host_state == HOST_RUNNING:
                raise RealDeskHostError("duplicate_start_refused")
            if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
                raise RealDeskHostError("refused:order_mutation_gate_must_remain_disabled")
            if self.feed_bundle is None:
                self._host_state = HOST_REFUSED
                self._last_refuse = "feed_bundle_required"
                raise RealDeskHostError(self._last_refuse)

            # Re-check collector liveness before start (stale PID / restart).
            live = self.feed_bundle.liveness_probe.report()
            if not live.process_alive:
                self._host_state = HOST_REFUSED
                self._last_refuse = (
                    f"collector_process_not_alive:{live.process_state}:{live.reason_code}"
                )
                self._note("startup_refused", self._last_refuse)
                raise RealDeskHostError(self._last_refuse)

            if connect_feeds:
                if not self.allow_explicit_feed_connect:
                    raise RealDeskHostError("feed_connect_not_allowed")
                if self.feed_bundle.connect is not None and not self._feed_connected:
                    # Explicit operator-approved connect only — still no order APIs.
                    self.feed_bundle.connect()
                    self._feed_connected = True
                    self._note("feeds_connected", "explicit")

            if self._operator is None:
                self._operator = self._build_operator()

            try:
                # Ensure session enabled in this host flow if caller only called start.
                if not self._operator.session_real_enabled:
                    raise RealDeskHostError("session_real_not_enabled")
                payload = self._operator.start(now=now, after_restart=after_restart)
            except (RealOperatorError, RealDeskHostError) as error:
                self._host_state = HOST_REFUSED
                self._last_refuse = str(error)
                self._note("startup_failed", str(error)[:300])
                raise RealDeskHostError(f"startup_failed:{error}") from error

            RealReadOnlyDeskHost._active = self
            self._host_state = HOST_RUNNING
            self._last_refuse = None
            self._note("started", "read_only_desk_host")
            return self.unified_status(now=now)

    def supervise_once(self, now: datetime | None = None) -> dict[str, Any]:
        """One supervision cycle: feed/collector observation + periodic reconciliation."""
        with self._lock:
            if self._host_state != HOST_RUNNING or self._operator is None:
                raise RealDeskHostError("host_not_running")
            clock = now or datetime.now(timezone.utc)

            # Visible fail-closed if collector identity is lost mid-session.
            live = self.feed_bundle.liveness_probe.report() if self.feed_bundle else None
            if live is not None and not live.process_alive:
                self._note(
                    "collector_liveness_lost",
                    f"{live.process_state}:{live.reason_code}",
                )

            try:
                self._operator.tick(now=clock)
            except RealOperatorError as error:
                self._note("tick_refused", str(error)[:200])
                raise RealDeskHostError(str(error)) from error
            return self.unified_status(now=clock)

    def stop(self) -> dict[str, Any]:
        """Graceful shutdown. Does not terminate the collector process."""
        with self._lock:
            self._host_state = HOST_STOPPING
            evidence = self.unified_status()
            if self._operator is not None:
                try:
                    self._operator.stop()
                except Exception:  # noqa: BLE001
                    pass
                self._operator = None
            if self.feed_bundle is not None:
                try:
                    self.feed_bundle.shutdown_feeds()
                except Exception:  # noqa: BLE001
                    pass
            self._feed_connected = False
            if RealReadOnlyDeskHost._active is self:
                RealReadOnlyDeskHost._active = None
            self._host_state = HOST_STOPPED
            self._note("stopped", "collector_untouched")
            out = dict(evidence)
            out["host_state"] = HOST_STOPPED
            out["collector_untouched"] = True
            out["ready"] = False
            out["started"] = False
            out["session_real_enabled"] = False
            return out

    def unified_status(self, now: datetime | None = None) -> dict[str, Any]:
        """Unified non-secret operational status."""
        clock = now or datetime.now(timezone.utc)
        op_status: dict[str, Any] = {}
        if self._operator is not None:
            try:
                op_status = self._operator.status()
            except Exception:  # noqa: BLE001
                op_status = {"error": "operator_status_unavailable"}

        feed_snap = None
        liveness = self._ensure_liveness_probe().report().to_dict()
        if self.feed_bundle is not None:
            try:
                feed_snap = self.feed_bundle.observe_feed_health(clock).to_dict()
                liveness = feed_snap.get("collector_liveness") or liveness
            except Exception as error:  # noqa: BLE001
                feed_snap = {"error": type(error).__name__}

        blocked: list[str] = []
        if self._last_refuse:
            blocked.append(self._last_refuse)
        for reason in op_status.get("blocked_reasons") or []:
            if reason not in blocked:
                blocked.append(str(reason))
        if feed_snap and feed_snap.get("collector_state") not in (None, "HEALTHY"):
            blocked.append(
                f"collector:{feed_snap.get('collector_state')}:{feed_snap.get('collector_evidence')}"
            )
        if liveness and not liveness.get("process_alive"):
            blocked.append(
                f"collector_process:{liveness.get('process_state')}:{liveness.get('reason_code')}"
            )
        if feed_snap:
            if feed_snap.get("underlying_feed_state") not in (None, "CONNECTED"):
                blocked.append(f"underlying:{feed_snap.get('underlying_feed_state')}")
            if feed_snap.get("options_feed_allowed") is False:
                blocked.append(f"options:{feed_snap.get('options_feed_state')}")

        payload = {
            "host_state": self._host_state,
            "runtime_state": op_status.get("app_state"),
            "session_real_enabled": bool(op_status.get("session_real_enabled")),
            "risk_confirmation_present": bool(op_status.get("risk_confirmation_present")),
            "risk_profile_id": op_status.get("risk_profile_id"),
            "started": bool(op_status.get("started")),
            "ready": bool(op_status.get("ready")) and self._host_state == HOST_RUNNING,
            "order_mutation_enabled": False,
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "collector_liveness": liveness,
            "collector_process_state": liveness.get("process_state"),
            "collector_data_freshness": (
                None if feed_snap is None else feed_snap.get("collector_evidence")
            ),
            "collector_health_state": (
                None if feed_snap is None else feed_snap.get("collector_state")
            ),
            "underlying_feed_state": (
                None if feed_snap is None else feed_snap.get("underlying_feed_state")
            ),
            "options_feed_state": (
                None if feed_snap is None else feed_snap.get("options_feed_state")
            ),
            "broker_connection_state": op_status.get("broker_connection_state"),
            "reconciliation_status": op_status.get("reconciliation_status"),
            "last_successful_reconciliation_at": op_status.get(
                "last_successful_reconciliation_at"
            ),
            "unresolved_discrepancy_count": op_status.get("unresolved_discrepancy_count"),
            "open_broker_order_count": op_status.get("open_broker_order_count"),
            "broker_position_count": op_status.get("broker_position_count"),
            "real_execution_gate_status": op_status.get("real_execution_gate_status"),
            "blocked_reasons": blocked,
            "last_refuse_reason": self._last_refuse or op_status.get("last_refuse_reason"),
            "feeds": feed_snap,
            "operator": op_status,
            "notes_tail": list(self._notes[-5:]),
            "endurance_claim": None,  # never claim multi-hour endurance without a completed test
        }
        return payload

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self.unified_status()

    @classmethod
    def reset_active_for_tests(cls) -> None:
        cls._active = None
