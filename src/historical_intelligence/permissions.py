"""Dataset permission gate for M3.

The historical NIFTY CSV's status is taken from the M2.5 permission register
(single source of truth). A genuine source may be opened, stored or replayed only
when its latest recorded permission is AVAILABLE_AND_AUTHORISED and grants every
use in REQUIRED_INGESTION_USES.
"""

from __future__ import annotations

from src.research_datasets.permissions import DEFAULT_SOURCES, HISTORICAL_CSV_SOURCE_ID

from .models import (
    PERM_AUTHORISED,
    REQUIRED_INGESTION_USES,
    PermissionDecision,
    PermissionRecord,
)


def default_permission_records() -> tuple[PermissionRecord, ...]:
    """Seed records mirrored from the M2.5 register (no grants are added here)."""
    out = []
    for source, perm in DEFAULT_SOURCES:
        if source.source_id != HISTORICAL_CSV_SOURCE_ID:
            continue
        out.append(PermissionRecord(
            source_id=source.source_id,
            status=perm.permission_status,
            granted_uses=tuple(sorted(u for u, ok in perm.grants.items() if ok)),
            evidence=f"Mirrored from M2.5 register: {perm.evidence_reference}",
            recorded_at=perm.last_reviewed_at,
        ))
    return tuple(out)


def evaluate_permission(record: PermissionRecord | None, source_id: str) -> PermissionDecision:
    if record is None:
        return PermissionDecision(source_id, False, "NOT_REGISTERED", REQUIRED_INGESTION_USES,
                                  ("Source has no recorded permission; fail closed",))
    missing = tuple(u for u in REQUIRED_INGESTION_USES if u not in record.granted_uses)
    reasons = []
    if record.status != PERM_AUTHORISED:
        reasons.append(f"Permission status is {record.status}, not {PERM_AUTHORISED}")
    if missing:
        reasons.append(f"Uses not granted: {', '.join(missing)}")
    return PermissionDecision(source_id, not reasons, record.status, missing, tuple(reasons))


__all__ = ["HISTORICAL_CSV_SOURCE_ID", "default_permission_records", "evaluate_permission"]
