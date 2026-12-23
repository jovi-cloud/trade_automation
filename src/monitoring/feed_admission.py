"""Live feed health contract for PAPER admission (M2 admission safety closure).

One classification shared by the supervisor's paper feed gate, the engine's live PAPER runtime
and the desktop dashboard, so they cannot disagree about whether the feed may admit new entries.

It does not measure anything itself. It reads the existing M2 assessment
(``OperationalFeedHealthMonitor`` -> ``UnifiedFeedHealthReport``) or the L10.3 snapshot
(``OperationalFeedMonitor`` -> ``SubsystemHealthSnapshot``) together with evidence about the
collector process and the age of the evidence, and reduces them to one admission state:

    HEALTHY        explicitly healthy, reconciliation complete, evidence fresh: may admit
    RECONCILING    historical reconciliation in progress or not caught up: no new entries
    DEGRADED       a subsystem is degraded (stale feed, persistence, data quality,
                   reconciliation failure or overdue, auth, database): no new entries
    DISCONNECTED   websocket not connected or the collector process is not running
    UNKNOWN        evidence missing, malformed, stale, undated or unverifiable
    MARKET_CLOSED  no session in progress; nothing to admit

Only HEALTHY is admissible, and only once ``FeedAdmissionGuard`` has seen enough distinct fresh
healthy observations. Every other state and every missing input fails closed. Feed health says
nothing about settlement (F1) and F1 says nothing about feed health; neither is consulted here.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Mapping

from src.integrations.kite.feed_health import (
    HEALTH_DATA_QUALITY_DEGRADED,
    HEALTH_FEED_CONNECTING,
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    HEALTH_MARKET_CLOSED,
    HEALTH_MARKET_HOLIDAY,
    HEALTH_PERSISTENCE_DEGRADED,
    HEALTH_RECONCILIATION_DEGRADED,
    HEALTH_SPECIAL_SESSION,
    HEALTH_UNKNOWN,
    STATE_DEGRADED,
    STATE_DISABLED,
    STATE_HEALTHY,
    STATE_RECONCILING,
    STATE_UNKNOWN,
)

FEED_HEALTHY = "HEALTHY"
FEED_RECONCILING = "RECONCILING"
FEED_DEGRADED = "DEGRADED"
FEED_DISCONNECTED = "DISCONNECTED"
FEED_UNKNOWN = "UNKNOWN"
FEED_MARKET_CLOSED = "MARKET_CLOSED"

FEED_STATES = (FEED_HEALTHY, FEED_RECONCILING, FEED_DEGRADED, FEED_DISCONNECTED, FEED_UNKNOWN,
               FEED_MARKET_CLOSED)

ADMISSION_ALLOWED = "ALLOWED"
ADMISSION_BLOCKED = "BLOCKED"

REASON_HEALTHY = "FEED_HEALTHY"
REASON_EVIDENCE_MISSING = "FEED_EVIDENCE_MISSING"
REASON_EVIDENCE_STALE = "FEED_EVIDENCE_STALE"
REASON_EVIDENCE_FRESHNESS_UNKNOWN = "FEED_EVIDENCE_FRESHNESS_UNKNOWN"
REASON_ASSESSMENT_FAILED = "FEED_ASSESSMENT_FAILED"
REASON_COLLECTOR_DOWN = "COLLECTOR_NOT_RUNNING"
REASON_COLLECTOR_LIVENESS_UNKNOWN = "COLLECTOR_LIVENESS_UNKNOWN"
REASON_CALENDAR_UNVERIFIED = "CALENDAR_UNVERIFIED"
REASON_MARKET_CLOSED = "MARKET_CLOSED"
REASON_FEED_DISCONNECTED = "FEED_DISCONNECTED"
REASON_FEED_CONNECTING = "FEED_CONNECTING"
REASON_FEED_STALE = "FEED_STALE"
REASON_RECONCILIATION_UNKNOWN = "RECONCILIATION_UNKNOWN"
REASON_RECONCILIATION_DISABLED = "RECONCILIATION_DISABLED"
REASON_RECONCILIATION_IN_PROGRESS = "RECONCILIATION_IN_PROGRESS"
REASON_RECONCILIATION_OVERDUE = "RECONCILIATION_OVERDUE"
REASON_RECONCILIATION_DEGRADED = "RECONCILIATION_DEGRADED"
REASON_RECONCILIATION_NOT_CAUGHT_UP = "RECONCILIATION_NOT_CAUGHT_UP"
REASON_PERSISTENCE_DEGRADED = "PERSISTENCE_DEGRADED"
REASON_DATA_QUALITY_DEGRADED = "DATA_QUALITY_DEGRADED"
REASON_AUTH_INVALID = "AUTH_INVALID"
REASON_DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
REASON_STATE_UNRECOGNISED = "FEED_STATE_UNRECOGNISED"
REASON_RECOVERY_UNCONFIRMED = "RECOVERY_UNCONFIRMED"

RECOVERY_NOT_REQUIRED = "NOT_REQUIRED"
RECOVERY_REQUIRED = "REQUIRED"
RECOVERY_CONFIRMING = "CONFIRMING"
RECOVERY_CONFIRMED = "CONFIRMED"

# Distinct fresh HEALTHY observations required before admission after start-up or after any
# non-HEALTHY observation. Conservative default; it gates entries only and never exits.
DEFAULT_RECOVERY_OBSERVATIONS = 2

_OPEN_OVERALL = (HEALTH_HEALTHY, HEALTH_SPECIAL_SESSION)
_CLOSED_OVERALL = (HEALTH_MARKET_CLOSED, HEALTH_MARKET_HOLIDAY)
_DEGRADED_OVERALL = {
    HEALTH_FEED_STALE: REASON_FEED_STALE,
    HEALTH_PERSISTENCE_DEGRADED: REASON_PERSISTENCE_DEGRADED,
    HEALTH_RECONCILIATION_DEGRADED: REASON_RECONCILIATION_DEGRADED,
    HEALTH_DATA_QUALITY_DEGRADED: REASON_DATA_QUALITY_DEGRADED,
}


@dataclass(frozen=True)
class FeedHealthEvidence:
    """Inputs to the classification. ``None`` always means "not known" and fails closed."""

    assessed_at: datetime | None
    overall_state: str | None
    reconciliation_state: str | None
    reconciliation_caught_up: bool | None
    collector_alive: bool | None
    evidence_fresh: bool | None
    evidence_age_seconds: float | None = None
    connection_state: str | None = None
    calendar_verified: bool | None = None
    is_market_open: bool | None = None
    reconciling_overdue: bool = False
    auth_valid: bool | None = None
    db_available: bool | None = None
    last_tick_at: datetime | None = None
    tick_age_seconds: float | None = None
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class FeedHealthAssessment:
    state: str
    admissible: bool
    reason_code: str
    detail: str
    assessed_at: datetime | None = None
    evidence_age_seconds: float | None = None
    overall_state: str | None = None
    reconciliation_state: str | None = None
    connection_state: str | None = None
    last_tick_at: datetime | None = None
    tick_age_seconds: float | None = None
    recovery: str = RECOVERY_NOT_REQUIRED
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def admission(self) -> str:
        return ADMISSION_ALLOWED if self.admissible else ADMISSION_BLOCKED

    def summary(self) -> str:
        return f"{self.state} {self.reason_code}: {self.detail}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "admission": self.admission,
            "admissible": self.admissible,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "assessed_at": self.assessed_at.isoformat() if self.assessed_at else None,
            "evidence_age_seconds": self.evidence_age_seconds,
            "overall_state": self.overall_state,
            "reconciliation_state": self.reconciliation_state,
            "connection_state": self.connection_state,
            "last_tick_at": self.last_tick_at.isoformat() if self.last_tick_at else None,
            "tick_age_seconds": self.tick_age_seconds,
            "recovery": self.recovery,
            "reasons": list(self.reasons),
        }


def unknown_assessment(reason_code: str, detail: str, *,
                       assessed_at: datetime | None = None) -> FeedHealthAssessment:
    return FeedHealthAssessment(state=FEED_UNKNOWN, admissible=False, reason_code=reason_code,
                                detail=detail, assessed_at=assessed_at,
                                recovery=RECOVERY_REQUIRED)


def classify_feed_health(ev: FeedHealthEvidence | None) -> FeedHealthAssessment:
    """Pure fail-closed classification. First matching rule wins."""
    if ev is None:
        return unknown_assessment(REASON_EVIDENCE_MISSING, "no feed health evidence is available")

    def out(state: str, code: str, detail: str) -> FeedHealthAssessment:
        admissible = state == FEED_HEALTHY
        return FeedHealthAssessment(
            state=state, admissible=admissible, reason_code=code, detail=detail,
            assessed_at=ev.assessed_at, evidence_age_seconds=ev.evidence_age_seconds,
            overall_state=ev.overall_state, reconciliation_state=ev.reconciliation_state,
            connection_state=ev.connection_state, last_tick_at=ev.last_tick_at,
            tick_age_seconds=ev.tick_age_seconds,
            recovery=RECOVERY_NOT_REQUIRED if admissible else RECOVERY_REQUIRED,
            reasons=tuple(ev.reasons),
        )

    age = ev.evidence_age_seconds
    age_txt = "undated" if age is None else f"{age:.0f}s old"
    overall = ev.overall_state
    recon = ev.reconciliation_state

    if ev.collector_alive is False:
        return out(FEED_DISCONNECTED, REASON_COLLECTOR_DOWN, "collector process is not running")
    if overall is None:
        return out(FEED_UNKNOWN, REASON_EVIDENCE_MISSING, "no feed health evidence is available")
    if ev.evidence_fresh is None:
        return out(FEED_UNKNOWN, REASON_EVIDENCE_FRESHNESS_UNKNOWN,
                   f"freshness of collector evidence cannot be established ({age_txt})")
    if ev.evidence_fresh is False:
        return out(FEED_UNKNOWN, REASON_EVIDENCE_STALE, f"collector evidence is stale ({age_txt})")
    if ev.collector_alive is None:
        return out(FEED_UNKNOWN, REASON_COLLECTOR_LIVENESS_UNKNOWN,
                   "collector process liveness is unknown")
    if ev.calendar_verified is False or overall == HEALTH_UNKNOWN:
        return out(FEED_UNKNOWN, REASON_CALENDAR_UNVERIFIED if ev.calendar_verified is False
                   else REASON_STATE_UNRECOGNISED,
                   "NSE session is unverified or feed state is UNKNOWN")
    if overall in _CLOSED_OVERALL:
        return out(FEED_MARKET_CLOSED, REASON_MARKET_CLOSED, f"no NSE session in progress ({overall})")
    if overall == HEALTH_FEED_DISCONNECTED:
        return out(FEED_DISCONNECTED, REASON_FEED_DISCONNECTED, "market data websocket is disconnected")
    if overall == HEALTH_FEED_CONNECTING:
        return out(FEED_DISCONNECTED, REASON_FEED_CONNECTING,
                   "market data websocket is connecting; no confirmed connection yet")
    if recon is None or recon == STATE_UNKNOWN:
        return out(FEED_UNKNOWN, REASON_RECONCILIATION_UNKNOWN, "reconciliation state is unknown")
    if recon == STATE_DISABLED:
        return out(FEED_DEGRADED, REASON_RECONCILIATION_DISABLED,
                   "historical reconciliation is disabled; completeness cannot be confirmed")
    if ev.reconciling_overdue:
        return out(FEED_DEGRADED, REASON_RECONCILIATION_OVERDUE,
                   "reconciliation has been in progress longer than the allowed duration")
    if recon == STATE_RECONCILING:
        return out(FEED_RECONCILING, REASON_RECONCILIATION_IN_PROGRESS,
                   "historical candle reconciliation is in progress")
    if recon == STATE_DEGRADED:
        return out(FEED_DEGRADED, REASON_RECONCILIATION_DEGRADED, "historical reconciliation is degraded")
    if recon != STATE_HEALTHY:
        return out(FEED_UNKNOWN, REASON_RECONCILIATION_UNKNOWN,
                   f"unrecognised reconciliation state {recon!r}")
    if overall in _DEGRADED_OVERALL:
        detail = "; ".join(ev.reasons) or overall
        return out(FEED_DEGRADED, _DEGRADED_OVERALL[overall], detail)
    if ev.reconciliation_caught_up is not True:
        return out(FEED_RECONCILING, REASON_RECONCILIATION_NOT_CAUGHT_UP,
                   "historical candle reconciliation has not caught up")
    if ev.auth_valid is False:
        return out(FEED_DEGRADED, REASON_AUTH_INVALID, "Kite authentication session is invalid or expired")
    if ev.db_available is False:
        return out(FEED_DEGRADED, REASON_DATABASE_UNAVAILABLE, "PostgreSQL database health check failed")
    if overall in _OPEN_OVERALL:
        if ev.is_market_open is False:
            return out(FEED_MARKET_CLOSED, REASON_MARKET_CLOSED, "no NSE session in progress")
        return out(FEED_HEALTHY, REASON_HEALTHY,
                   f"feed healthy, reconciliation complete, evidence {age_txt}")
    return out(FEED_UNKNOWN, REASON_STATE_UNRECOGNISED, f"unrecognised feed state {overall!r}")


def evidence_from_report(report: Any, *, collector_alive: bool | None, evidence_fresh: bool | None,
                         evidence_age_seconds: float | None = None, auth_valid: bool | None = None,
                         db_available: bool | None = None) -> FeedHealthEvidence:
    """Adapter for the M2 ``UnifiedFeedHealthReport``. Missing attributes become unknown."""
    if report is None:
        return FeedHealthEvidence(
            assessed_at=None, overall_state=None, reconciliation_state=None,
            reconciliation_caught_up=None, collector_alive=collector_alive,
            evidence_fresh=evidence_fresh, evidence_age_seconds=evidence_age_seconds)
    recon = getattr(report, "reconciliation_health", None)
    tick = getattr(report, "tick_health", None)
    status = getattr(report, "calendar_verification_status", None)
    session_expired = getattr(recon, "session_expired", None)
    if auth_valid is None and session_expired is True:
        auth_valid = False
    return FeedHealthEvidence(
        assessed_at=getattr(report, "assessed_at", None),
        overall_state=getattr(report, "overall_state", None),
        reconciliation_state=getattr(recon, "state", None),
        reconciliation_caught_up=getattr(recon, "caught_up", None),
        collector_alive=collector_alive,
        evidence_fresh=evidence_fresh,
        evidence_age_seconds=evidence_age_seconds,
        connection_state=getattr(tick, "connection_state", None),
        calendar_verified=None if status is None else str(status).upper() == "VERIFIED",
        is_market_open=getattr(report, "is_market_open", None),
        reconciling_overdue=bool(getattr(recon, "reconciling_overdue", False)),
        auth_valid=auth_valid,
        db_available=db_available,
        last_tick_at=getattr(tick, "last_tick_at", None),
        tick_age_seconds=getattr(tick, "tick_age_seconds", None),
        reasons=tuple(getattr(report, "reasons", ()) or ()),
    )


def evidence_from_snapshot(snap: Any) -> FeedHealthEvidence:
    """Adapter for the L10.3 ``SubsystemHealthSnapshot``.

    There, ``collector_alive`` already means "the collector status file was written within the
    provider's freshness window", so it is both the liveness and the freshness evidence.
    """
    alive = getattr(snap, "collector_alive", None)
    expired = getattr(snap, "reconciliation_session_expired", None)
    auth = getattr(snap, "auth_valid", None)
    if expired is True:
        auth = False
    return FeedHealthEvidence(
        assessed_at=getattr(snap, "assessed_at", None),
        overall_state=getattr(snap, "feed_overall_state", None),
        reconciliation_state=getattr(snap, "reconciliation_state", None),
        reconciliation_caught_up=getattr(snap, "reconciliation_caught_up", None),
        collector_alive=alive,
        evidence_fresh=alive,
        is_market_open=getattr(snap, "is_market_open", None),
        auth_valid=auth,
        db_available=getattr(snap, "db_available", None),
        last_tick_at=getattr(snap, "last_tick_at", None),
        tick_age_seconds=getattr(snap, "tick_age_seconds", None),
        reasons=tuple(getattr(snap, "reasons", ()) or ()),
    )


class FeedAdmissionGuard:
    """Requires verified recovery before admission.

    After construction (a restart) and after any non-HEALTHY observation, admission stays blocked
    until ``required_observations`` HEALTHY assessments backed by distinct, strictly newer
    evidence have been seen. Re-reading the same evidence never counts twice, and evidence older
    than the last unhealthy observation never counts. This gates new entries only.
    """

    def __init__(self, *, required_observations: int = DEFAULT_RECOVERY_OBSERVATIONS) -> None:
        if required_observations < 1:
            raise ValueError("required_observations must be at least 1")
        self._required = required_observations
        self._streak = 0
        self._last_token: Any = None
        self._watermark: Any = None
        self._was_unhealthy = False
        self._last: FeedHealthAssessment | None = None

    @property
    def last(self) -> FeedHealthAssessment | None:
        return self._last

    def evaluate(self, assessment: FeedHealthAssessment, *, evidence_token: Any) -> FeedHealthAssessment:
        if not assessment.admissible:
            self._streak = 0
            self._was_unhealthy = True
            if evidence_token is not None:
                self._watermark = evidence_token
            self._last = assessment
            return assessment
        if evidence_token is None:
            result = replace(assessment, admissible=False, reason_code=REASON_RECOVERY_UNCONFIRMED,
                             detail="healthy assessment is not tied to dated evidence",
                             recovery=RECOVERY_REQUIRED)
            self._last = result
            return result
        newer = self._last_token is None or evidence_token > self._last_token
        if newer and (self._watermark is None or evidence_token > self._watermark):
            self._streak += 1
            self._last_token = evidence_token
        if self._streak >= self._required:
            result = replace(assessment, recovery=RECOVERY_CONFIRMED if self._was_unhealthy
                             else RECOVERY_NOT_REQUIRED)
        else:
            result = replace(
                assessment, admissible=False, reason_code=REASON_RECOVERY_UNCONFIRMED,
                detail=(f"feed reports HEALTHY; awaiting recovery confirmation "
                        f"({self._streak}/{self._required} fresh healthy observations)"),
                recovery=RECOVERY_CONFIRMING)
        self._last = result
        return result


def assessment_from_mapping(data: Mapping[str, Any] | None) -> FeedHealthAssessment:
    """Rebuild an assessment received over IPC. Anything malformed is UNKNOWN, never HEALTHY."""
    if not isinstance(data, Mapping):
        return unknown_assessment(REASON_EVIDENCE_MISSING, "engine did not report feed health")
    state = data.get("state")
    reason = data.get("reason_code")
    if state not in FEED_STATES or not isinstance(reason, str):
        return unknown_assessment(REASON_STATE_UNRECOGNISED, "engine feed health report is malformed")
    admissible = data.get("admissible") is True and state == FEED_HEALTHY
    age = data.get("evidence_age_seconds")
    reasons = data.get("reasons") or ()
    return FeedHealthAssessment(
        state=state, admissible=admissible, reason_code=reason,
        detail=str(data.get("detail") or ""),
        evidence_age_seconds=float(age) if isinstance(age, (int, float)) else None,
        overall_state=data.get("overall_state"), reconciliation_state=data.get("reconciliation_state"),
        connection_state=data.get("connection_state"),
        tick_age_seconds=data.get("tick_age_seconds") if isinstance(data.get("tick_age_seconds"), (int, float)) else None,
        recovery=str(data.get("recovery") or RECOVERY_REQUIRED),
        reasons=tuple(str(r) for r in reasons) if isinstance(reasons, (list, tuple)) else (),
    )
