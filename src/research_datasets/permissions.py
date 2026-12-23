"""Dataset source registry and fail-closed, per-use permission gate for QORVEX M2.5."""

from __future__ import annotations

from typing import Iterable

from .models import (
    ALL_USES,
    PERM_AVAILABLE_AND_AUTHORISED,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    PROV_GENUINE_HISTORICAL,
    PROV_SYNTHETIC_TEST_FIXTURE,
    SOURCE_TYPE_LOCAL_FILE,
    SOURCE_TYPE_OPERATIONAL_DATABASE,
    SOURCE_TYPE_REFERENCE,
    SOURCE_TYPE_RESEARCH_STORE,
    SOURCE_TYPE_SYNTHETIC,
    USE_HISTORICAL_REPLAY,
    USE_LOCAL_TEMPORARY_PROCESSING,
    USE_PERMANENT_STORAGE,
    USE_READ,
    USE_RESEARCH,
    DatasetSource,
    PermissionDecision,
    SourcePermission,
)


SYNTHETIC_SOURCE_ID = "QORVEX_SYNTHETIC_DATASET_FIXTURES"
HISTORICAL_CSV_SOURCE_ID = "NIFTY_HISTORICAL_CSV_5M"

_REVIEWED = "2026-12-20T00:00:00.000000+00:00"


def grants(*allowed: str) -> dict[str, bool]:
    return {use: use in allowed for use in ALL_USES}


NO_GRANTS = grants()

DEFAULT_SOURCES: tuple[tuple[DatasetSource, SourcePermission], ...] = (
    (
        DatasetSource(
            HISTORICAL_CSV_SOURCE_ID,
            "Offline historical NIFTY 50 5-minute CSV (research/candidate_datasets/NIFTY 50_5minute.csv)",
            SOURCE_TYPE_LOCAL_FILE,
            "Local candidate CSV of NIFTY 5m OHLC, 2015-01-09 to 2026-01-22 IST.",
            known_findings=(
                "Recorded audit findings (M2.0.1, handover): 204,167 rows; 2,734 dates; 100% zero volume; "
                "8 intraday gap sessions; 22 short/partial sessions; 135 records outside 09:15-15:25 IST; "
                "final 2026-01-22 14:25 bar incomplete; 38,024/38,025 overlapping bars match trading_desk. "
                "Technically suitable for isolated price-structure/trend/volatility/regime research only after "
                "masking gap, partial/special sessions and the final bar. Unsuitable for volume/VWAP. "
                "Licensing UNKNOWN."
            ),
        ),
        SourcePermission(
            HISTORICAL_CSV_SOURCE_ID,
            PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
            NO_GRANTS,
            _REVIEWED,
            "Provenance/licensing UNKNOWN (docs/research/M2_0_1_DATA_INTEGRITY_AND_PERMISSION_GATE.md)",
            _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "NSE_CALENDAR_JSON",
            "QORVEX NSE market calendar (config/nse_calendar.json)",
            SOURCE_TYPE_REFERENCE,
            "Session and holiday reference used for expected-observation schedules.",
        ),
        SourcePermission(
            "NSE_CALENDAR_JSON",
            PERM_AVAILABLE_AND_AUTHORISED,
            grants(USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_RESEARCH),
            _REVIEWED,
            "Data permission register: nse_calendar.json AVAILABLE_AND_AUTHORISED (M2.0.1 section 9)",
            _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "M2_1_OFFICIAL_MACRO",
            "M2.1 official macro observations (RBI, MoSPI, US Treasury, EIA) via MacroDataStore",
            SOURCE_TYPE_RESEARCH_STORE,
            "Point-in-time official macro releases; no macro database currently exists on disk.",
        ),
        SourcePermission(
            "M2_1_OFFICIAL_MACRO",
            PERM_AVAILABLE_AND_AUTHORISED,
            grants(USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_PERMANENT_STORAGE, USE_HISTORICAL_REPLAY,
                   USE_RESEARCH),
            _REVIEWED,
            "Official public sources with attribution (M2.0.1 section 10; M2.1 sources register). "
            "Redistribution not granted.",
            _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "M2_2_SECTOR_FEEDS",
            "M2.2 NSE sector index candles via SectorIntelligenceStore",
            SOURCE_TYPE_RESEARCH_STORE,
            "NSE sector index candles; live/historical feeds not authorised.",
        ),
        SourcePermission(
            "M2_2_SECTOR_FEEDS", PERM_AVAILABLE_PERMISSION_UNCONFIRMED, NO_GRANTS, _REVIEWED,
            "docs/research/M2_2_SOURCES_AND_PERMISSIONS.md", _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "M2_3_INDIA_VIX",
            "M2.3 India VIX observations via VolatilityResearchStore",
            SOURCE_TYPE_RESEARCH_STORE,
            "India VIX; no genuine VIX stored.",
        ),
        SourcePermission(
            "M2_3_INDIA_VIX", PERM_AVAILABLE_PERMISSION_UNCONFIRMED, NO_GRANTS, _REVIEWED,
            "docs/research/M2_3_INDIA_VIX_SOURCES_AND_PERMISSIONS.md", _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "M2_4_CONSTITUENT_PRICES",
            "M2.4 NIFTY constituent prices via BreadthResearchStore",
            SOURCE_TYPE_RESEARCH_STORE,
            "Point-in-time constituent prices; no genuine data authorised.",
        ),
        SourcePermission(
            "M2_4_CONSTITUENT_PRICES", PERM_PAID_SUBSCRIPTION_REQUIRED, NO_GRANTS, _REVIEWED,
            "docs/research/M2_4_CONSTITUENT_SOURCES_AND_PERMISSIONS.md", _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            "KITE_NIFTY_POSTGRES_BARS",
            "NIFTY 1m/5m bars in trading_desk / nifty_market_ops PostgreSQL (Kite-sourced)",
            SOURCE_TYPE_OPERATIONAL_DATABASE,
            "Operational databases; M2.5 never connects to PostgreSQL.",
        ),
        SourcePermission(
            "KITE_NIFTY_POSTGRES_BARS", PERM_AVAILABLE_PERMISSION_UNCONFIRMED, NO_GRANTS, _REVIEWED,
            "Kite historical storage/replay PENDING_ZERODHA (M2.0.1 section 9)", _REVIEWED,
        ),
    ),
    (
        DatasetSource(
            SYNTHETIC_SOURCE_ID,
            "QORVEX deterministic synthetic dataset fixtures",
            SOURCE_TYPE_SYNTHETIC,
            "Test fixtures only. Never market evidence.",
        ),
        SourcePermission(
            SYNTHETIC_SOURCE_ID,
            PERM_AVAILABLE_AND_AUTHORISED,
            grants(USE_READ, USE_LOCAL_TEMPORARY_PROCESSING, USE_PERMANENT_STORAGE, USE_HISTORICAL_REPLAY,
                   USE_RESEARCH),
            _REVIEWED,
            "Generated locally; only SYNTHETIC_TEST_FIXTURE provenance accepted; redistribution not granted.",
            _REVIEWED,
        ),
    ),
)


def required_build_uses(*, persist: bool) -> tuple[str, ...]:
    uses = [USE_READ, USE_LOCAL_TEMPORARY_PROCESSING]
    if persist:
        uses.append(USE_PERMANENT_STORAGE)
    return tuple(uses)


def evaluate_permission(
    source: DatasetSource | None,
    permission: SourcePermission | None,
    *,
    uses: Iterable[str],
    provenances: Iterable[str] = (),
) -> PermissionDecision:
    """Fail closed: every requested use must be explicitly granted under AVAILABLE_AND_AUTHORISED."""
    uses_t = tuple(dict.fromkeys(uses))
    provs = set(provenances)
    if PROV_GENUINE_HISTORICAL in provs and USE_HISTORICAL_REPLAY not in uses_t:
        uses_t = uses_t + (USE_HISTORICAL_REPLAY,)
    source_id = source.source_id if source else (permission.source_id if permission else "<unknown>")

    def deny(status: str, reason: str, denied: tuple[str, ...] = uses_t) -> PermissionDecision:
        evidence = permission.evidence_reference if permission else None
        return PermissionDecision(source_id, uses_t, False, status, denied, reason, evidence)

    if source is None:
        return deny("UNREGISTERED", "source is not registered")
    if permission is None:
        return deny("NO_PERMISSION_RECORD", "no effective permission record")
    unknown = [u for u in uses_t if u not in ALL_USES]
    if unknown:
        return deny(permission.permission_status, f"unknown uses {unknown}")
    is_synthetic = source.source_type == SOURCE_TYPE_SYNTHETIC
    if is_synthetic and provs - {PROV_SYNTHETIC_TEST_FIXTURE}:
        return deny(permission.permission_status, "synthetic source may only supply SYNTHETIC_TEST_FIXTURE data")
    if not is_synthetic and PROV_SYNTHETIC_TEST_FIXTURE in provs:
        return deny(permission.permission_status, "synthetic provenance requires the synthetic fixture source")
    if permission.permission_status != PERM_AVAILABLE_AND_AUTHORISED:
        return deny(permission.permission_status, f"source permission is {permission.permission_status}")
    denied = tuple(u for u in uses_t if not permission.granted(u))
    if denied:
        return deny(permission.permission_status, f"uses not granted: {', '.join(denied)}", denied)
    return PermissionDecision(
        source_id, uses_t, True, permission.permission_status, (), "authorised", permission.evidence_reference
    )
