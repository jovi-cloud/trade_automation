"""Build REAL runtime prerequisites from authoritative application state (R1.5).

Sources:
- Owner desk_config risk profile (``load_active_risk_profile``) + session confirmation.
- Collector health (``CollectorStatusSource.observe`` / ``collector_view_for``).
- Underlying / options feed status (``FEED_CONNECTED`` or ``assess().allowed``).

Missing, stale, UNKNOWN, or unreadable evidence fails closed. Never invents risk values.
Does not place, modify, or cancel orders. Does not open live Kite connections.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from src.desk_ops.feeds import FEED_CONNECTED
from src.desk_ops.health import HEALTHY, collector_view_for
from src.execution.real_runtime import RealRuntimePrerequisites


@dataclass(frozen=True)
class PrerequisiteObservation:
    """Non-secret evidence snapshot used to build gates and operator status."""

    prerequisites: RealRuntimePrerequisites
    risk_profile_id: str | None
    risk_fingerprint: str | None
    risk_owner_approved: bool
    risk_session_confirmed: bool
    collector_state: str | None
    collector_evidence: str | None
    underlying_feed_state: str | None
    options_feed_state: str | None
    gaps: tuple[str, ...]
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_profile_id": self.risk_profile_id,
            "risk_fingerprint_present": bool(self.risk_fingerprint),
            "risk_owner_approved": self.risk_owner_approved,
            "risk_session_confirmed": self.risk_session_confirmed,
            "collector_state": self.collector_state,
            "collector_evidence": self.collector_evidence,
            "underlying_feed_state": self.underlying_feed_state,
            "options_feed_state": self.options_feed_state,
            "gaps": list(self.gaps),
            "detail": self.detail,
            "prerequisites": {
                "risk_owner_approved": self.prerequisites.risk_owner_approved,
                "risk_session_confirmed": self.prerequisites.risk_session_confirmed,
                "risk_profile_id": self.prerequisites.risk_profile_id,
                "underlying_feed_healthy": self.prerequisites.underlying_feed_healthy,
                "options_feed_healthy": self.prerequisites.options_feed_healthy,
                "collector_healthy": self.prerequisites.collector_healthy,
            },
        }


def _feed_healthy(feed: Any, now: datetime) -> tuple[bool, str | None]:
    """Return (healthy, state_label). Missing feed → not healthy."""
    if feed is None:
        return False, None
    # Prefer options assess() when present (trading-ready, not transport-only).
    assess = getattr(feed, "assess", None)
    if callable(assess):
        try:
            assessment = assess(now)
            allowed = bool(getattr(assessment, "allowed", False))
            return allowed, "ALLOWED" if allowed else "NOT_ALLOWED"
        except Exception:  # noqa: BLE001
            return False, "ASSESS_ERROR"
    status_fn = getattr(feed, "status", None)
    if not callable(status_fn):
        return False, "INVALID_FEED"
    try:
        status = status_fn(now)
        state = getattr(status, "state", None)
        return state == FEED_CONNECTED, None if state is None else str(state)
    except Exception:  # noqa: BLE001
        return False, "STATUS_ERROR"


def observe_real_prerequisites(
    *,
    now: datetime,
    desk_config_path: Path | str | None,
    confirmed_risk_fingerprint: str | None,
    collector_source: Any | None,
    underlying_feed: Any | None,
    options_feed: Any | None,
    max_collector_evidence_age_seconds: int | None = None,
) -> PrerequisiteObservation:
    """Evaluate gates from live application state at ``now``."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    gaps: list[str] = []
    detail_parts: list[str] = []

    risk_owner_approved = False
    risk_session_confirmed = False
    risk_profile_id: str | None = None
    risk_fingerprint: str | None = None
    age_bound = max_collector_evidence_age_seconds

    if desk_config_path is None:
        gaps.append("desk_config_path_missing")
    else:
        try:
            from src.desk_ops.owner_inputs import OwnerInputError, load_active_risk_profile

            profile = load_active_risk_profile(desk_config_path)
            risk_owner_approved = True
            risk_profile_id = (
                None
                if profile.get("risk_profile_id") is None
                else str(profile.get("risk_profile_id"))
            )
            risk_fingerprint = (
                None if profile.get("fingerprint") is None else str(profile.get("fingerprint"))
            )
            if age_bound is None:
                raw_age = profile.get("max_collector_evidence_age_seconds")
                if raw_age is not None:
                    age_bound = int(raw_age)
            if not risk_profile_id:
                gaps.append("risk_profile_id_missing")
            if not risk_fingerprint:
                gaps.append("risk_fingerprint_missing")
            elif not confirmed_risk_fingerprint:
                gaps.append("risk_session_confirmation_required")
            elif str(confirmed_risk_fingerprint) != risk_fingerprint:
                gaps.append("risk_profile_changed_since_confirmation")
            else:
                risk_session_confirmed = True
        except Exception as error:  # noqa: BLE001
            # OwnerInputError and validation failures → fail closed.
            name = type(error).__name__
            msg = str(error)
            gaps.append(f"risk_profile_unavailable:{name}")
            detail_parts.append(msg[:200])

    if collector_source is None:
        gaps.append("collector_source_missing")
        collector_state = None
        collector_evidence = None
        collector_healthy = False
    else:
        view = collector_view_for(
            collector_source, now, max_age_seconds=age_bound
        )
        collector_state = view.state
        collector_evidence = view.evidence
        collector_healthy = view.state == HEALTHY
        if not collector_healthy:
            gaps.append(f"collector_unhealthy:{view.state}:{view.evidence}")

    underlying_ok, underlying_state = _feed_healthy(underlying_feed, now)
    if underlying_feed is None:
        gaps.append("underlying_feed_source_missing")
    elif not underlying_ok:
        gaps.append(f"underlying_feed_unhealthy:{underlying_state or 'unknown'}")

    options_ok, options_state = _feed_healthy(options_feed, now)
    if options_feed is None:
        gaps.append("options_feed_source_missing")
    elif not options_ok:
        gaps.append(f"options_feed_unhealthy:{options_state or 'unknown'}")

    prereqs = RealRuntimePrerequisites(
        risk_owner_approved=risk_owner_approved,
        risk_session_confirmed=risk_session_confirmed,
        risk_profile_id=risk_profile_id,
        underlying_feed_healthy=underlying_ok,
        options_feed_healthy=options_ok,
        collector_healthy=collector_healthy if collector_source is not None else False,
        detail=";".join(detail_parts)[:500],
    )
    # Align gaps with prerequisite missing_reasons for operator display.
    for reason in prereqs.missing_reasons():
        if reason not in gaps and not any(g.startswith(reason) for g in gaps):
            gaps.append(reason)

    return PrerequisiteObservation(
        prerequisites=prereqs,
        risk_profile_id=risk_profile_id,
        risk_fingerprint=risk_fingerprint,
        risk_owner_approved=risk_owner_approved,
        risk_session_confirmed=risk_session_confirmed,
        collector_state=collector_state,
        collector_evidence=collector_evidence,
        underlying_feed_state=underlying_state,
        options_feed_state=options_state,
        gaps=tuple(gaps),
        detail=";".join(detail_parts)[:500],
    )
