"""Constituent source registry and fail-closed permission gate for QORVEX M2.4."""

from __future__ import annotations

from .models import (
    ALL_PROVENANCES,
    PERM_AVAILABLE_AND_AUTHORISED,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_BLOCKED,
    PERM_NOT_AVAILABLE,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    PROV_GENUINE_HISTORICAL,
    PROV_SYNTHETIC_TEST_FIXTURE,
    SOURCE_TYPE_BROKER_API,
    SOURCE_TYPE_EXCHANGE_PUBLIC,
    SOURCE_TYPE_LICENSED_VENDOR,
    SOURCE_TYPE_LOCAL_ARCHIVE,
    SOURCE_TYPE_SYNTHETIC,
    USE_HISTORICAL_RESEARCH,
    USE_INGEST,
    USE_LIVE_RESEARCH,
    BreadthSource,
    PermissionDecision,
    SourcePermission,
)


SYNTHETIC_SOURCE_ID = "QORVEX_SYNTHETIC_FIXTURES"

_REVIEWED_AT = "2026-12-20T00:00:00.000000+00:00"

DEFAULT_SOURCES: tuple[tuple[BreadthSource, SourcePermission], ...] = (
    (
        BreadthSource(
            source_id="NSE_INDICES_LICENSED_CONSTITUENTS",
            source_name="NSE Indices Limited licensed constituent, weight and historical index data",
            source_type=SOURCE_TYPE_LICENSED_VENDOR,
            description="Point-in-time NIFTY 50 membership, free-float weights and corporate-action adjusted history.",
        ),
        SourcePermission(
            source_id="NSE_INDICES_LICENSED_CONSTITUENTS",
            permission_status=PERM_PAID_SUBSCRIPTION_REQUIRED,
            permitted_use="NONE_UNTIL_LICENSED",
            storage_permission=False,
            historical_replay_permission=False,
            effective_date=_REVIEWED_AT,
            evidence_reference="docs/research/M2_0_NIFTY_CONSTITUENT_DATA_AUDIT.md",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
    (
        BreadthSource(
            source_id="NSE_PUBLIC_WEBSITE_CONSTITUENTS",
            source_name="NSE India public website index constituent display",
            source_type=SOURCE_TYPE_EXCHANGE_PUBLIC,
            description="Current constituent list viewable by a person; not a point-in-time history.",
        ),
        SourcePermission(
            source_id="NSE_PUBLIC_WEBSITE_CONSTITUENTS",
            permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
            permitted_use="MANUAL_VIEWING_ONLY",
            storage_permission=False,
            historical_replay_permission=False,
            effective_date=_REVIEWED_AT,
            evidence_reference="Public visibility does not authorise automated retrieval or permanent storage.",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
    (
        BreadthSource(
            source_id="NSE_WEBSITE_AUTOMATED_SCRAPING",
            source_name="Automated scraping of NSE web pages",
            source_type=SOURCE_TYPE_EXCHANGE_PUBLIC,
            description="Programmatic extraction of NSE pages.",
        ),
        SourcePermission(
            source_id="NSE_WEBSITE_AUTOMATED_SCRAPING",
            permission_status=PERM_BLOCKED,
            permitted_use="NONE",
            storage_permission=False,
            historical_replay_permission=False,
            effective_date=_REVIEWED_AT,
            evidence_reference="Owner policy: no NSE scraping.",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
    (
        BreadthSource(
            source_id="KITE_CONSTITUENT_HISTORICAL_CANDLES",
            source_name="Zerodha Kite Connect equity instruments and historical candles",
            source_type=SOURCE_TYPE_BROKER_API,
            description="Constituent OHLC history via an authenticated broker API; no index membership history.",
        ),
        SourcePermission(
            source_id="KITE_CONSTITUENT_HISTORICAL_CANDLES",
            permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
            permitted_use="NONE_UNTIL_CONFIRMED",
            storage_permission=False,
            historical_replay_permission=False,
            effective_date=_REVIEWED_AT,
            evidence_reference="Permanent storage and historical replay clarification PENDING_ZERODHA.",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
    (
        BreadthSource(
            source_id="LOCAL_HISTORICAL_CONSTITUENT_ARCHIVE",
            source_name="Local point-in-time constituent archive",
            source_type=SOURCE_TYPE_LOCAL_ARCHIVE,
            description="No local constituent membership or constituent price archive exists.",
        ),
        SourcePermission(
            source_id="LOCAL_HISTORICAL_CONSTITUENT_ARCHIVE",
            permission_status=PERM_NOT_AVAILABLE,
            permitted_use="NONE",
            storage_permission=False,
            historical_replay_permission=False,
            effective_date=_REVIEWED_AT,
            evidence_reference="nifty_market_ops holds NIFTY index bars only (instruments count = 1).",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
    (
        BreadthSource(
            source_id=SYNTHETIC_SOURCE_ID,
            source_name="QORVEX deterministic synthetic test fixtures",
            source_type=SOURCE_TYPE_SYNTHETIC,
            description="Hand-built fixtures for tests. Never market evidence.",
        ),
        SourcePermission(
            source_id=SYNTHETIC_SOURCE_ID,
            permission_status=PERM_AVAILABLE_AND_AUTHORISED,
            permitted_use="SYNTHETIC_TEST_FIXTURES_ONLY",
            storage_permission=True,
            historical_replay_permission=True,
            effective_date=_REVIEWED_AT,
            evidence_reference="Generated locally; accepted only with SYNTHETIC_TEST_FIXTURE provenance.",
            last_reviewed_at=_REVIEWED_AT,
        ),
    ),
)


def evaluate_permission(
    source: BreadthSource | None,
    permission: SourcePermission | None,
    *,
    use: str,
    provenance: str,
) -> PermissionDecision:
    """Fail-closed decision: anything not explicitly authorised for this use is refused."""
    source_id = source.source_id if source else (permission.source_id if permission else "<unknown>")

    def deny(status: str, reason: str) -> PermissionDecision:
        return PermissionDecision(source_id, use, False, status, reason)

    if source is None:
        return deny("UNREGISTERED", "source is not registered")
    if permission is None:
        return deny("NO_PERMISSION_RECORD", "no effective permission record")
    if provenance not in ALL_PROVENANCES:
        return deny(permission.permission_status, f"invalid provenance {provenance!r}")
    is_synthetic_source = source.source_type == SOURCE_TYPE_SYNTHETIC
    if is_synthetic_source and provenance != PROV_SYNTHETIC_TEST_FIXTURE:
        return deny(permission.permission_status, "synthetic source may only supply SYNTHETIC_TEST_FIXTURE data")
    if not is_synthetic_source and provenance == PROV_SYNTHETIC_TEST_FIXTURE:
        return deny(permission.permission_status, "synthetic provenance requires the synthetic fixture source")
    if permission.permission_status != PERM_AVAILABLE_AND_AUTHORISED:
        return deny(permission.permission_status, f"source permission is {permission.permission_status}")
    if use == USE_INGEST:
        if not permission.storage_permission:
            return deny(permission.permission_status, "storage permission not granted")
        if provenance == PROV_GENUINE_HISTORICAL and not permission.historical_replay_permission:
            return deny(permission.permission_status, "historical replay permission not granted")
    elif use == USE_HISTORICAL_RESEARCH:
        if not permission.historical_replay_permission:
            return deny(permission.permission_status, "historical replay permission not granted")
    elif use != USE_LIVE_RESEARCH:
        return deny(permission.permission_status, f"unknown use {use!r}")
    return PermissionDecision(source_id, use, True, permission.permission_status, "authorised")
