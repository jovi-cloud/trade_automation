"""Controlled REAL read-only validation harness (R1.7).

Runs observation cycles against injected or production-shaped dependencies.
Mandatory ``data_source`` classification on every report and evidence record.
Does not auto-connect live Kite or start the collector.
Does not place/modify/cancel orders.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.execution.broker_read import BrokerReadError, BrokerReadPort
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.read_only_readiness import ReadinessReport, assess_read_only_readiness
from src.execution.real_readonly_desk_host import RealReadOnlyDeskHost
from src.execution.reconciliation import OrderReconciliationEngine
from src.execution.session_evidence import SessionEvidenceRecorder
from src.execution.validation_sources import (
    LIVE_SOURCES,
    SOURCE_MOCK,
    is_live_source,
    require_source,
)


class ValidationHarnessError(RuntimeError):
    """Validation harness refused an action (fail closed)."""


@dataclass
class ReadOnlyValidationHarness:
    """Source-classified validation workflow over the R1.6 desk host stack."""

    data_source: str
    evidence: SessionEvidenceRecorder
    host: RealReadOnlyDeskHost | None = None
    broker_read: BrokerReadPort | None = None
    # Live sources require this explicit flag; still does not auto-connect.
    allow_live_validation: bool = False
    _observations: int = field(default=0, init=False)
    _last_readiness: ReadinessReport | None = field(default=None, init=False, repr=False)
    _last_cycle: dict[str, Any] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self.data_source = require_source(self.data_source)
        if self.evidence.data_source != self.data_source:
            raise ValidationHarnessError(
                f"evidence_source_mismatch:harness={self.data_source} "
                f"evidence={self.evidence.data_source}"
            )
        if is_live_source(self.data_source) and not self.allow_live_validation:
            raise ValidationHarnessError(
                "live_validation_not_approved: set allow_live_validation=True only "
                "after explicit operator approval (see live validation checklist)"
            )
        if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
            raise ValidationHarnessError("order_mutation_gate_must_remain_disabled")
        for forbidden in ("place_order", "modify_order", "cancel_order"):
            if hasattr(self, forbidden) and callable(getattr(self, forbidden)):
                raise ValidationHarnessError(f"forbidden_order_api_surface:{forbidden}")

    def begin(self, **payload: Any) -> dict[str, Any]:
        return self.evidence.start_session(
            harness="ReadOnlyValidationHarness",
            allow_live_validation=self.allow_live_validation,
            **payload,
        )

    def end(self, **payload: Any) -> dict[str, Any]:
        return self.evidence.stop_session(observations=self._observations, **payload)

    def assess_readiness(self, *, now: datetime | None = None, **kwargs: Any) -> ReadinessReport:
        clock = now or datetime.now(timezone.utc)
        host = self.host
        feed = None if host is None else host.feed_bundle
        liveness = None
        if feed is not None:
            liveness = feed.liveness_probe.report()
        report = assess_read_only_readiness(
            data_source=self.data_source,
            now=clock,
            desk_config_path=None if host is None else host.paths.desk_config,
            risk_session_confirmed=kwargs.get("risk_session_confirmed"),
            confirmed_risk_fingerprint=kwargs.get("confirmed_risk_fingerprint"),
            underlying_feed=None if feed is None else feed.underlying_feed,
            options_feed=None if feed is None else feed.options_feed,
            collector_source=None if feed is None else feed.collector_source,
            max_collector_evidence_age_seconds=(
                None if feed is None else feed.max_collector_evidence_age_seconds
            ),
            collector_liveness_report=liveness,
            broker_read=self.broker_read
            or (None if host is None else host.broker_read),
            provider=None if host is None else host.provider,
            host_state=None if host is None else host._host_state,  # noqa: SLF001
            session_real_enabled=(
                None
                if host is None or host.operator is None
                else host.operator.session_real_enabled
            ),
            reconciliation_status=kwargs.get("reconciliation_status"),
            kite_session_file_present=kwargs.get("kite_session_file_present"),
            test_feed_health=kwargs.get("test_feed_health", True),
            test_collector=kwargs.get("test_collector", True),
            test_broker_read=kwargs.get("test_broker_read", True),
            test_kite_auth=kwargs.get("test_kite_auth", True),
        )
        self._last_readiness = report
        self.evidence.record(
            "readiness_assessment",
            overall=report.overall,
            checks=[c.to_dict() for c in report.checks],
        )
        return report

    def observe_cycle(self, *, now: datetime | None = None) -> dict[str, Any]:
        """One validation cycle: feeds, collector, broker read, optional recon."""
        clock = now or datetime.now(timezone.utc)
        if clock.tzinfo is None:
            raise ValueError("now must be timezone-aware")

        cycle: dict[str, Any] = {
            "data_source": self.data_source,
            "at": clock.astimezone(timezone.utc).isoformat(),
            "order_mutation_enabled": False,
        }

        host = self.host
        feed = None if host is None else host.feed_bundle
        if feed is None:
            cycle["feeds"] = {"result": "BLOCKED", "detail": "feed_bundle_missing"}
            self.evidence.record_blocking(reason="feed_bundle_missing")
        else:
            snap = feed.observe_feed_health(clock).to_dict()
            cycle["feeds"] = snap
            self.evidence.record_health(**snap)
            self.evidence.record_feed_state(
                underlying=snap.get("underlying_feed_state"),
                options=snap.get("options_feed_state"),
                options_allowed=snap.get("options_feed_allowed"),
            )
            self.evidence.record_collector(
                **(snap.get("collector_liveness") or {}),
                collector_state=snap.get("collector_state"),
                collector_evidence=snap.get("collector_evidence"),
            )
            if snap.get("options_feed_allowed") is False:
                self.evidence.record_blocking(reason="options_feed_unhealthy")
            if snap.get("underlying_feed_state") not in (None, "CONNECTED"):
                self.evidence.record_blocking(
                    reason=f"underlying:{snap.get('underlying_feed_state')}"
                )
            live = snap.get("collector_liveness") or {}
            if not live.get("process_alive"):
                self.evidence.record_blocking(
                    reason=f"collector_process:{live.get('process_state')}"
                )

        broker = self.broker_read or (None if host is None else host.broker_read)
        if broker is None:
            cycle["broker_read"] = {
                "result": "NOT_TESTED",
                "detail": "broker_read_not_bound",
            }
        else:
            try:
                snapshot = broker.fetch_snapshot()
                cycle["broker_read"] = {
                    "result": "PASS" if snapshot.complete else "BLOCKED",
                    "complete": snapshot.complete,
                    "order_count": len(snapshot.orders),
                    "trade_count": len(snapshot.trades),
                    "position_count": len(snapshot.positions),
                    "detail": snapshot.detail,
                }
                self.evidence.record_broker_read(**cycle["broker_read"])
                if not snapshot.complete:
                    self.evidence.record_blocking(reason="incomplete_broker_snapshot")
                # Reconciliation against host ledger when available.
                if host is not None and host.operator is not None and host.operator._runtime:  # noqa: SLF001
                    engine = host.operator._runtime.engine  # noqa: SLF001
                    report = engine.reconcile_snapshot(snapshot)
                    cycle["reconciliation"] = {
                        "complete": report.complete,
                        "matched": report.matched,
                        "blocked": report.blocked,
                        "discrepancy_count": len(report.discrepancies),
                    }
                    self.evidence.record_reconciliation(**cycle["reconciliation"])
                    if report.blocked:
                        self.evidence.record_blocking(
                            reason="reconciliation_blocked",
                            codes=[d.code for d in report.discrepancies[:8]],
                        )
                    else:
                        self.evidence.record_recovery(reason="reconciliation_matched")
                elif host is not None and getattr(host, "paths", None) is not None:
                    # Ledger-only recon path when runtime not started.
                    from src.execution.ledger import BrokerOrderLedger

                    ledger = BrokerOrderLedger(host.paths.ledger)
                    try:
                        engine = OrderReconciliationEngine(ledger)
                        report = engine.reconcile_snapshot(snapshot)
                        cycle["reconciliation"] = {
                            "complete": report.complete,
                            "matched": report.matched,
                            "blocked": report.blocked,
                            "discrepancy_count": len(report.discrepancies),
                        }
                        self.evidence.record_reconciliation(**cycle["reconciliation"])
                    finally:
                        ledger.close()
            except BrokerReadError as error:
                cycle["broker_read"] = {
                    "result": "BLOCKED",
                    "detail": f"broker_read_error:{type(error).__name__}",
                }
                self.evidence.record_broker_read(**cycle["broker_read"])
                self.evidence.record_blocking(reason="broker_read_error")

        if host is not None and host._host_state == "RUNNING":  # noqa: SLF001
            try:
                status = host.supervise_once(now=clock)
                cycle["host_supervision"] = {
                    "ready": status.get("ready"),
                    "blocked_reasons": status.get("blocked_reasons"),
                    "reconciliation_status": status.get("reconciliation_status"),
                }
            except Exception as error:  # noqa: BLE001
                cycle["host_supervision"] = {
                    "result": "BLOCKED",
                    "detail": type(error).__name__,
                }
                self.evidence.record_blocking(reason=f"supervise:{type(error).__name__}")

        self._observations += 1
        self._last_cycle = cycle
        return cycle

    def record_disconnect(self, component: str, detail: str) -> dict[str, Any]:
        return self.evidence.record_feed_state(
            component=component, state="DISCONNECTED", detail=detail
        )

    def record_recovery_event(self, component: str, detail: str) -> dict[str, Any]:
        return self.evidence.record_recovery(component=component, detail=detail)

    def last_cycle(self) -> dict[str, Any]:
        return dict(self._last_cycle)

    def last_readiness(self) -> ReadinessReport | None:
        return self._last_readiness


def build_mock_validation_harness(
    *,
    evidence_path: Path | str,
    host: RealReadOnlyDeskHost | None = None,
    broker_read: BrokerReadPort | None = None,
) -> ReadOnlyValidationHarness:
    """Convenience builder that forces MOCK source classification."""
    evidence = SessionEvidenceRecorder(Path(evidence_path), data_source=SOURCE_MOCK)
    return ReadOnlyValidationHarness(
        data_source=SOURCE_MOCK,
        evidence=evidence,
        host=host,
        broker_read=broker_read,
        allow_live_validation=False,
    )
