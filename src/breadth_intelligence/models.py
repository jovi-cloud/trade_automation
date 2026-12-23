"""Domain models and constants for QORVEX M2.4 Breadth Intelligence Foundation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal


# Source permission states (Section 3). Only AVAILABLE_AND_AUTHORISED can ever pass a gate.
PERM_AVAILABLE_AND_AUTHORISED = "AVAILABLE_AND_AUTHORISED"
PERM_AVAILABLE_PERMISSION_UNCONFIRMED = "AVAILABLE_PERMISSION_UNCONFIRMED"
PERM_PAID_SUBSCRIPTION_REQUIRED = "PAID_SUBSCRIPTION_REQUIRED"
PERM_BLOCKED = "BLOCKED"
PERM_NOT_AVAILABLE = "NOT_AVAILABLE"

ALL_PERMISSION_STATUSES = frozenset(
    {
        PERM_AVAILABLE_AND_AUTHORISED,
        PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        PERM_PAID_SUBSCRIPTION_REQUIRED,
        PERM_BLOCKED,
        PERM_NOT_AVAILABLE,
    }
)

# Provenance classifications.
PROV_GENUINE_HISTORICAL = "GENUINE_HISTORICAL"
PROV_GENUINE_LIVE = "GENUINE_LIVE"
PROV_DERIVED = "DERIVED"
PROV_SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"

ALL_PROVENANCES = frozenset(
    {PROV_GENUINE_HISTORICAL, PROV_GENUINE_LIVE, PROV_DERIVED, PROV_SYNTHETIC_TEST_FIXTURE}
)
GENUINE_PROVENANCES = frozenset({PROV_GENUINE_HISTORICAL, PROV_GENUINE_LIVE, PROV_DERIVED})

# Source types.
SOURCE_TYPE_LICENSED_VENDOR = "LICENSED_VENDOR"
SOURCE_TYPE_EXCHANGE_PUBLIC = "EXCHANGE_PUBLIC_WEBSITE"
SOURCE_TYPE_BROKER_API = "BROKER_API"
SOURCE_TYPE_LOCAL_ARCHIVE = "LOCAL_ARCHIVE"
SOURCE_TYPE_SYNTHETIC = "SYNTHETIC_TEST_FIXTURE"

ALL_SOURCE_TYPES = frozenset(
    {
        SOURCE_TYPE_LICENSED_VENDOR,
        SOURCE_TYPE_EXCHANGE_PUBLIC,
        SOURCE_TYPE_BROKER_API,
        SOURCE_TYPE_LOCAL_ARCHIVE,
        SOURCE_TYPE_SYNTHETIC,
    }
)

# Query data modes. Genuine and synthetic data are never mixed in one result.
MODE_GENUINE_ONLY = "GENUINE_ONLY"
MODE_SYNTHETIC_ONLY = "SYNTHETIC_ONLY"
ALL_DATA_MODES = frozenset({MODE_GENUINE_ONLY, MODE_SYNTHETIC_ONLY})

SYNTHETIC_DISCLAIMER = "SYNTHETIC_TEST_FIXTURE_NOT_MARKET_EVIDENCE"
RESEARCH_DISCLAIMER = "DESCRIPTIVE_RESEARCH_ONLY_NOT_A_TRADING_SIGNAL"

# Data uses evaluated by the permission gate.
USE_INGEST = "INGEST"
USE_HISTORICAL_RESEARCH = "HISTORICAL_RESEARCH"
USE_LIVE_RESEARCH = "LIVE_RESEARCH"

# Row quality statuses.
QUALITY_VALID = "VALID"
QUALITY_SUSPECT = "SUSPECT"
QUALITY_STALE = "STALE"
QUALITY_MISSING_DATA = "MISSING_DATA"

ALL_QUALITY_STATUSES = frozenset({QUALITY_VALID, QUALITY_SUSPECT, QUALITY_STALE, QUALITY_MISSING_DATA})

INSTRUMENT_CONSTITUENT = "CONSTITUENT"
INSTRUMENT_INDEX = "INDEX"
ALL_INSTRUMENT_KINDS = frozenset({INSTRUMENT_CONSTITUENT, INSTRUMENT_INDEX})

# Report statuses.
STATUS_AVAILABLE = "AVAILABLE"
STATUS_PARTIAL = "PARTIAL_COVERAGE"
STATUS_UNAVAILABLE = "UNAVAILABLE"

# Per-constituent exclusion reasons (never converted into zero returns).
EXCL_NO_OBSERVATION = "NO_OBSERVATION_AT_OR_BEFORE_AS_OF"
EXCL_STALE = "STALE_OBSERVATION"
EXCL_INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
EXCL_QUALITY = "NON_VALID_QUALITY"

# Weighted contribution statuses.
WEIGHTS_UNAVAILABLE_NOT_AUTHORISED = "UNAVAILABLE_NO_AUTHORISED_WEIGHTS"
WEIGHTS_UNAVAILABLE_INCOMPLETE = "UNAVAILABLE_INCOMPLETE_WEIGHTS"

# Breadth regimes (descriptive only).
REGIME_BROAD_POSITIVE = "BROAD_POSITIVE_PARTICIPATION"
REGIME_NARROW_POSITIVE = "NARROW_POSITIVE_PARTICIPATION"
REGIME_BROAD_NEGATIVE = "BROAD_NEGATIVE_PARTICIPATION"
REGIME_NARROW_NEGATIVE = "NARROW_NEGATIVE_PARTICIPATION"
REGIME_MIXED = "MIXED_PARTICIPATION"
REGIME_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
REGIME_UNKNOWN = "UNKNOWN_STALE_OR_UNAVAILABLE"

TREND_EXPANDING = "BREADTH_EXPANSION"
TREND_DETERIORATING = "BREADTH_DETERIORATION"
TREND_STABLE = "BREADTH_STABLE"

LEADERSHIP_BROAD = "BROAD_LEADERSHIP"
LEADERSHIP_CONCENTRATED = "CONCENTRATED_LEADERSHIP"


class BreadthResearchError(Exception):
    """Base error for M2.4 breadth research."""


class BreadthValidationError(BreadthResearchError):
    """Raised when membership, price, weight or source inputs fail validation."""


class BreadthPermissionError(BreadthResearchError):
    """Raised when a source is not explicitly authorised for the requested use."""


class BreadthStorageError(BreadthResearchError):
    """Raised when the breadth store cannot complete a write (e.g. lock retries exhausted)."""


def parse_utc(ts: datetime | str) -> datetime:
    """Parse an ISO timestamp; naive values are treated as UTC."""
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_utc_iso(ts: datetime | str) -> str:
    """Canonical fixed-width UTC ISO string so stored timestamps compare lexically."""
    return parse_utc(ts).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class BreadthSource:
    source_id: str
    source_name: str
    source_type: str
    description: str


@dataclass(frozen=True)
class SourcePermission:
    source_id: str
    permission_status: str
    permitted_use: str
    storage_permission: bool
    historical_replay_permission: bool
    effective_date: str
    evidence_reference: str
    last_reviewed_at: str


@dataclass(frozen=True)
class PermissionDecision:
    source_id: str
    use: str
    allowed: bool
    permission_status: str
    reason: str


@dataclass(frozen=True)
class ConstituentMembership:
    """One revision of one membership tenure (`membership_id`) of an instrument in an index.

    Revision 1 is the original record. Revisions >= 2 are corrections and only become
    visible to as-of queries once `published_at` <= the query's knowledge time.
    `effective_to` is exclusive; None means the tenure is open.
    """

    index_id: str
    membership_id: str
    constituent_id: str
    instrument_symbol: str
    effective_from: str
    source_id: str
    provenance: str
    retrieved_at: str
    published_at: str
    instrument_name: str | None = None
    effective_to: str | None = None
    revision_id: int = 1
    quality_status: str = QUALITY_VALID


@dataclass(frozen=True)
class PriceObservation:
    instrument_id: str
    instrument_kind: str
    timeframe: str
    observation_timestamp: str
    close: Decimal
    source_id: str
    provenance: str
    retrieved_at: str
    published_at: str
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    volume: int | None = None
    revision_id: int = 1
    quality_status: str = QUALITY_VALID


@dataclass(frozen=True)
class ConstituentWeight:
    index_id: str
    constituent_id: str
    weight_pct: Decimal
    effective_at: str
    source_id: str
    provenance: str
    retrieved_at: str


@dataclass(frozen=True)
class IngestionResult:
    batch_id: str
    status: str
    inserted: int
    duplicates: int
    revisions: int


@dataclass(frozen=True)
class MembershipSnapshot:
    index_id: str
    as_of: str
    known_as_of: str
    data_mode: str
    members: tuple[ConstituentMembership, ...]
    status: str
    reason: str | None
    disclaimer: str | None

    @property
    def constituent_ids(self) -> tuple[str, ...]:
        return tuple(m.constituent_id for m in self.members)


@dataclass(frozen=True)
class ConstituentReturn:
    constituent_id: str
    observation_timestamp: str | None
    reference_timestamp: str | None
    return_pct: Decimal | None
    exclusion_reason: str | None


@dataclass(frozen=True)
class Coverage:
    member_count: int
    valid_count: int
    excluded: tuple[tuple[str, str], ...]

    @property
    def coverage_pct(self) -> Decimal | None:
        if self.member_count == 0:
            return None
        return Decimal(self.valid_count) / Decimal(self.member_count) * Decimal("100")


@dataclass(frozen=True)
class AdvanceDeclineReport:
    as_of: str
    return_periods: int
    status: str
    coverage: Coverage
    advancing: int | None
    declining: int | None
    unchanged: int | None
    net_advances: int | None
    advance_decline_ratio: Decimal | None
    advance_pct: Decimal | None
    decline_pct: Decimal | None
    unchanged_pct: Decimal | None
    note: str | None = None


@dataclass(frozen=True)
class MovingAverageWindowResult:
    window: int
    status: str
    valid_count: int
    above_count: int | None
    at_or_below_count: int | None
    pct_above: Decimal | None
    excluded: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class MovingAverageParticipationReport:
    as_of: str
    member_count: int
    windows: tuple[MovingAverageWindowResult, ...]


@dataclass(frozen=True)
class BreadthSnapshotPoint:
    as_of: str
    advance_pct: Decimal | None
    decline_pct: Decimal | None
    net_advance_pct: Decimal | None
    coverage_pct: Decimal | None


@dataclass(frozen=True)
class ParticipationReport:
    as_of: str
    return_periods: int
    status: str
    coverage: Coverage
    positive_pct: Decimal | None
    negative_pct: Decimal | None
    breadth_momentum: Decimal | None
    momentum_lag: int
    trend: str | None
    positive_persistence: int | None
    negative_persistence: int | None
    history: tuple[BreadthSnapshotPoint, ...]


@dataclass(frozen=True)
class WeightedContribution:
    status: str
    top_n: int
    top_n_share_pct: Decimal | None = None
    contributions: tuple[tuple[str, Decimal], ...] = ()
    note: str = "WEIGHTED_RETURN_APPROXIMATION_NOT_OFFICIAL_INDEX_CONTRIBUTION"


@dataclass(frozen=True)
class ConcentrationReport:
    as_of: str
    status: str
    coverage: Coverage
    top_n: int
    positive_driver_count: int | None
    negative_driver_count: int | None
    top_n_positive_return_share_pct: Decimal | None
    equal_weight_mean_return_pct: Decimal | None
    index_return_pct: Decimal | None
    index_direction_agreement: str | None
    weighted_contribution: WeightedContribution
    basis: str = "EQUAL_WEIGHT_RETURN_CONCENTRATION_NOT_INDEX_CONTRIBUTION"


@dataclass(frozen=True)
class LeadershipReport:
    as_of: str
    status: str
    coverage: Coverage
    top_n: int
    leaders: tuple[tuple[str, Decimal], ...]
    laggards: tuple[tuple[str, Decimal], ...]
    leader_persistence: tuple[tuple[str, int], ...]
    rotation_rate: Decimal | None
    leadership_breadth: str | None
    history_timestamps: tuple[str, ...]


@dataclass(frozen=True)
class BreadthRegimeReport:
    as_of: str
    regime: str
    direction_basis: str | None
    direction_return_pct: Decimal | None
    advance_pct: Decimal | None
    decline_pct: Decimal | None
    coverage_pct: Decimal | None
    reasons: tuple[str, ...]
    disclaimer: str = RESEARCH_DISCLAIMER


@dataclass(frozen=True)
class DataQualityReport:
    index_id: str
    as_of: str
    data_mode: str
    member_count: int
    with_valid_latest: int
    stale: tuple[str, ...]
    missing: tuple[str, ...]
    non_valid_quality: tuple[str, ...]
    future_observations_excluded: int
    duplicate_events: int
    unauthorised_source_rows_excluded: int
    suspect_memberships: tuple[str, ...]
    latest_observation_by_constituent: tuple[tuple[str, str | None], ...] = field(default_factory=tuple)
