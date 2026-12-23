"""Read-only research API for QORVEX M2.4 Breadth Intelligence.

The service only reads from `BreadthResearchStore`. It is not wired into the
TradeDecisionEngine, the desktop UI or any execution path, and its outputs are
descriptive research, not trading signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

from .analytics import (
    BreadthAnalyticsConfig,
    advance_decline,
    classify_regime,
    compute_returns,
    concentration_report,
    constituent_return,
    leadership_report,
    moving_average_participation,
    participation_report,
)
from .models import (
    EXCL_NO_OBSERVATION,
    EXCL_QUALITY,
    EXCL_STALE,
    MODE_GENUINE_ONLY,
    MODE_SYNTHETIC_ONLY,
    QUALITY_VALID,
    RESEARCH_DISCLAIMER,
    STATUS_AVAILABLE,
    STATUS_UNAVAILABLE,
    SYNTHETIC_DISCLAIMER,
    USE_HISTORICAL_RESEARCH,
    AdvanceDeclineReport,
    BreadthRegimeReport,
    BreadthSource,
    ConcentrationReport,
    Coverage,
    DataQualityReport,
    LeadershipReport,
    MembershipSnapshot,
    MovingAverageParticipationReport,
    ParticipationReport,
    PermissionDecision,
    SourcePermission,
    to_utc_iso,
)
from .store import QE_DUPLICATE_PRICE, BreadthResearchStore, PriceQueryResult


R = TypeVar("R")


@dataclass(frozen=True)
class ResearchResult(Generic[R]):
    """Every service output is labelled with its data mode, time basis and disclaimers."""

    index_id: str
    data_mode: str
    as_of: str
    known_as_of: str
    membership_status: str
    membership_reason: str | None
    disclaimers: tuple[str, ...]
    report: R


@dataclass(frozen=True)
class SourceCatalogueEntry:
    source: BreadthSource
    permission: SourcePermission | None


class BreadthResearchService:
    """Read-only breadth research inspection interface."""

    def __init__(self, store: BreadthResearchStore, config: BreadthAnalyticsConfig | None = None) -> None:
        self._store = store
        self._config = config or BreadthAnalyticsConfig()

    @property
    def config(self) -> BreadthAnalyticsConfig:
        return self._config

    # ------------------------------------------------------------------ sources

    def source_catalogue(self) -> list[SourceCatalogueEntry]:
        return [SourceCatalogueEntry(s, self._store.current_permission(s.source_id)) for s in self._store.list_sources()]

    def permission_status(
        self, source_id: str, *, use: str = USE_HISTORICAL_RESEARCH, provenance: str = "GENUINE_HISTORICAL"
    ) -> PermissionDecision:
        return self._store.check_permission(source_id, use=use, provenance=provenance)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _disclaimers(data_mode: str) -> tuple[str, ...]:
        if data_mode == MODE_SYNTHETIC_ONLY:
            return (SYNTHETIC_DISCLAIMER, RESEARCH_DISCLAIMER)
        return (RESEARCH_DISCLAIMER,)

    def _snapshot(
        self, index_id: str, as_of: datetime | str, data_mode: str, known_as_of: datetime | str | None
    ) -> tuple[MembershipSnapshot, int]:
        result = self._store.membership_as_of(index_id, as_of, data_mode=data_mode, known_as_of=known_as_of)
        as_of_iso = to_utc_iso(as_of)
        known_iso = as_of_iso if known_as_of is None else to_utc_iso(known_as_of)
        if result.members:
            status, reason = STATUS_AVAILABLE, None
        elif data_mode == MODE_GENUINE_ONLY:
            status, reason = STATUS_UNAVAILABLE, "NO_AUTHORISED_GENUINE_POINT_IN_TIME_MEMBERSHIP"
        else:
            status, reason = STATUS_UNAVAILABLE, "NO_SYNTHETIC_MEMBERSHIP_AT_AS_OF"
        snapshot = MembershipSnapshot(
            index_id=index_id,
            as_of=as_of_iso,
            known_as_of=known_iso,
            data_mode=data_mode,
            members=result.members,
            status=status,
            reason=reason,
            disclaimer=SYNTHETIC_DISCLAIMER if data_mode == MODE_SYNTHETIC_ONLY else None,
        )
        return snapshot, result.unauthorised_excluded

    def _wrap(self, snapshot: MembershipSnapshot, report: R) -> ResearchResult[R]:
        return ResearchResult(
            index_id=snapshot.index_id,
            data_mode=snapshot.data_mode,
            as_of=snapshot.as_of,
            known_as_of=snapshot.known_as_of,
            membership_status=snapshot.status,
            membership_reason=snapshot.reason,
            disclaimers=self._disclaimers(snapshot.data_mode),
            report=report,
        )

    def _prices(
        self, ids: tuple[str, ...], as_of: datetime | str, data_mode: str, timeframe: str,
        known_as_of: datetime | str | None,
    ) -> PriceQueryResult:
        return self._store.price_history(
            ids, timeframe=timeframe, as_of=as_of, data_mode=data_mode, known_as_of=known_as_of
        )

    def _timeline(self, index_id: str, as_of: datetime | str, data_mode: str, timeframe: str) -> list[str]:
        ids = self._store.historical_constituent_ids(index_id, data_mode=data_mode)
        stamps = self._store.observation_timestamps(ids, timeframe=timeframe, as_of=as_of, data_mode=data_mode)
        as_of_iso = to_utc_iso(as_of)
        stamps = [s for s in stamps if s < as_of_iso]
        return stamps[-(self._config.history_points - 1):] + [as_of_iso] if self._config.history_points > 1 else [as_of_iso]

    def _index_return(
        self, index_id: str, as_of: datetime | str, data_mode: str, timeframe: str,
        known_as_of: datetime | str | None, periods: int,
    ) -> Decimal | None:
        series = self._prices((index_id,), as_of, data_mode, timeframe, known_as_of).series.get(index_id, ())
        return constituent_return(index_id, series, as_of, self._config, periods=periods).return_pct

    def _ad_at(
        self, index_id: str, as_of: datetime | str, data_mode: str, timeframe: str,
        known_as_of: datetime | str | None, periods: int,
    ) -> AdvanceDeclineReport:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        return advance_decline(snapshot.constituent_ids, prices.series, as_of, self._config, periods=periods)

    # ------------------------------------------------------------------ public reports

    def membership_as_of(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        known_as_of: datetime | str | None = None,
    ) -> MembershipSnapshot:
        return self._snapshot(index_id, as_of, data_mode, known_as_of)[0]

    def constituent_coverage(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[Coverage]:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        _, coverage = compute_returns(
            snapshot.constituent_ids, prices.series, as_of, self._config, periods=self._config.return_periods
        )
        return self._wrap(snapshot, coverage)

    def advance_decline_report(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[AdvanceDeclineReport]:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        return self._wrap(snapshot, advance_decline(snapshot.constituent_ids, prices.series, as_of, self._config))

    def moving_average_participation(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[MovingAverageParticipationReport]:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        return self._wrap(
            snapshot, moving_average_participation(snapshot.constituent_ids, prices.series, as_of, self._config)
        )

    def participation_report(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[ParticipationReport]:
        """Each historical snapshot uses the membership effective at that timestamp."""
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        periods = self._config.participation_return_periods
        history = [
            self._ad_at(index_id, ts, data_mode, timeframe, known_as_of, periods)
            for ts in self._timeline(index_id, as_of, data_mode, timeframe)
        ]
        return self._wrap(snapshot, participation_report(history, self._config))

    def concentration_report(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[ConcentrationReport]:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        periods = self._config.return_periods
        returns, coverage = compute_returns(snapshot.constituent_ids, prices.series, as_of, self._config, periods=periods)
        weights = self._store.weights_as_of(index_id, as_of, data_mode=data_mode)
        index_ret = self._index_return(index_id, as_of, data_mode, timeframe, known_as_of, periods)
        report = concentration_report(
            returns, coverage, as_of, self._config, weights=weights, index_return_pct=index_ret
        )
        return self._wrap(snapshot, report)

    def leadership_report(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[LeadershipReport]:
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        periods = self._config.return_periods
        history: list[tuple[str, Any, Coverage]] = []
        for ts in self._timeline(index_id, as_of, data_mode, timeframe):
            snap_t, _ = self._snapshot(index_id, ts, data_mode, known_as_of)
            prices = self._prices(snap_t.constituent_ids, ts, data_mode, timeframe, known_as_of)
            returns, coverage = compute_returns(snap_t.constituent_ids, prices.series, ts, self._config, periods=periods)
            history.append((to_utc_iso(ts), returns, coverage))
        return self._wrap(snapshot, leadership_report(history, self._config))

    def breadth_regime(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[BreadthRegimeReport]:
        """Direction basis: the index's own return when stored, else the equal-weight mean constituent return."""
        snapshot, _ = self._snapshot(index_id, as_of, data_mode, known_as_of)
        prices = self._prices(snapshot.constituent_ids, as_of, data_mode, timeframe, known_as_of)
        periods = self._config.return_periods
        ad = advance_decline(snapshot.constituent_ids, prices.series, as_of, self._config, periods=periods)
        direction = self._index_return(index_id, as_of, data_mode, timeframe, known_as_of, periods)
        basis: str | None = "INDEX_RETURN" if direction is not None else None
        if direction is None:
            returns, _ = compute_returns(snapshot.constituent_ids, prices.series, as_of, self._config, periods=periods)
            valid = [r.return_pct for r in returns if r.return_pct is not None]
            if valid:
                direction = sum(valid, Decimal("0")) / Decimal(len(valid))
                basis = "EQUAL_WEIGHT_MEAN_CONSTITUENT_RETURN"
        return self._wrap(snapshot, classify_regime(ad, self._config, direction_return_pct=direction, direction_basis=basis))

    def data_quality_report(
        self, index_id: str, as_of: datetime | str, *, data_mode: str = MODE_GENUINE_ONLY,
        timeframe: str = "1d", known_as_of: datetime | str | None = None,
    ) -> ResearchResult[DataQualityReport]:
        snapshot, unauthorised_members = self._snapshot(index_id, as_of, data_mode, known_as_of)
        ids = snapshot.constituent_ids
        prices = self._prices(ids, as_of, data_mode, timeframe, known_as_of)
        returns, _ = compute_returns(ids, prices.series, as_of, self._config, periods=1)
        reasons = {r.constituent_id: r.exclusion_reason for r in returns}
        latest = tuple(
            (cid, prices.series[cid][-1].observation_timestamp if prices.series.get(cid) else None) for cid in sorted(ids)
        )
        report = DataQualityReport(
            index_id=index_id,
            as_of=snapshot.as_of,
            data_mode=data_mode,
            member_count=len(ids),
            with_valid_latest=sum(
                1 for cid in ids if prices.series.get(cid) and prices.series[cid][-1].quality_status == QUALITY_VALID
                and reasons.get(cid) != EXCL_STALE
            ),
            stale=tuple(sorted(c for c, r in reasons.items() if r == EXCL_STALE)),
            missing=tuple(sorted(c for c, r in reasons.items() if r == EXCL_NO_OBSERVATION)),
            non_valid_quality=tuple(sorted(c for c, r in reasons.items() if r == EXCL_QUALITY)),
            future_observations_excluded=prices.future_excluded,
            duplicate_events=self._store.count_quality_events(event_type=QE_DUPLICATE_PRICE, instrument_ids=ids),
            unauthorised_source_rows_excluded=unauthorised_members + prices.unauthorised_excluded,
            suspect_memberships=tuple(sorted(m.constituent_id for m in snapshot.members if m.quality_status != QUALITY_VALID)),
            latest_observation_by_constituent=latest,
        )
        return self._wrap(snapshot, report)
