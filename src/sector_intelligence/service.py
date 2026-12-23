"""Read-only research inspection service and permission gate for QORVEX M2.2."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence

from .analytics import compute_relative_strength_report
from .models import (
    MODE_DERIVED_ANALYTICS,
    PERM_AVAILABLE_AND_AUTHORISED,
    SectorBreadthSummary,
    SectorDataUnavailableError,
    SectorDefinition,
    SectorRelativeStrengthRow,
    SectorSourcePermission,
)
from .store import SectorIntelligenceStore


class SectorResearchService:
    """Read-only research inspection interface over persisted sector observations."""

    def __init__(self, store: SectorIntelligenceStore) -> None:
        self._store = store

    def get_sector_catalog(self, *, include_benchmark: bool = True) -> list[SectorDefinition]:
        return self._store.list_sectors(include_benchmark=include_benchmark)

    def get_source_permissions(self) -> list[SectorSourcePermission]:
        return self._store.list_source_permissions()

    def assert_source_authorised(self, source_id: str) -> SectorSourcePermission:
        """Fail closed unless a source is explicitly AVAILABLE_AND_AUTHORISED."""
        for perm in self._store.list_source_permissions():
            if perm.source_id == source_id:
                if perm.permission_status != PERM_AVAILABLE_AND_AUTHORISED:
                    raise SectorDataUnavailableError(
                        f"Source {source_id!r} is not authorised for automated ingestion "
                        f"(status={perm.permission_status}): {perm.notes}"
                    )
                return perm
        raise SectorDataUnavailableError(f"Unknown sector source: {source_id!r}")

    def get_relative_strength_overview(
        self,
        *,
        benchmark_id: str = "NIFTY_50",
        timeframe: str = "1d",
        observation_mode: str | None = None,
        as_of: datetime | str | None = None,
        horizons: Sequence[int] = (1, 5, 20),
        stale_after_hours: float | None = None,
    ) -> dict[str, Any]:
        """Return sector rankings, NIFTY comparison, and breadth participation."""
        ref_as_of = as_of or datetime.now(timezone.utc)
        sectors = self._store.list_sectors(include_benchmark=True)
        candles_by_sector = {
            sec.sector_id: self._store.list_candles(
                sec.sector_id,
                timeframe=timeframe,
                observation_mode=observation_mode,
                as_of=ref_as_of,
            )
            for sec in sectors
        }
        rows, breadth = compute_relative_strength_report(
            sectors=sectors,
            candles_by_sector=candles_by_sector,
            benchmark_id=benchmark_id,
            timeframe=timeframe,
            as_of=ref_as_of,
            horizons=horizons,
            stale_after_hours=stale_after_hours,
        )
        return {
            "analytics_mode": MODE_DERIVED_ANALYTICS,
            "source_observation_mode": observation_mode or "UNFILTERED",
            "breadth": breadth,
            "sectors": rows,
        }

    def get_freshness_and_quality_report(
        self,
        *,
        timeframe: str = "1d",
        observation_mode: str | None = None,
        now: datetime | None = None,
        stale_after_hours: float = 48.0,
    ) -> list[dict[str, Any]]:
        """Summarise latest candle timestamp, mode, age, and quality per sector."""
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)

        report: list[dict[str, Any]] = []
        for sec in self._store.list_sectors(include_benchmark=True):
            candles = self._store.list_candles(
                sec.sector_id, timeframe=timeframe, observation_mode=observation_mode
            )
            if not candles:
                report.append(
                    {
                        "sector_id": sec.sector_id,
                        "display_name": sec.display_name,
                        "timeframe": timeframe,
                        "latest_timestamp": None,
                        "observation_mode": None,
                        "source_id": None,
                        "age_hours": None,
                        "is_stale": True,
                        "quality_status": "MISSING_DATA",
                    }
                )
                continue
            latest = candles[-1]
            dt = datetime.fromisoformat(latest.timestamp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            age_h = round((ref_now - dt).total_seconds() / 3600.0, 2)
            is_stale = age_h > stale_after_hours
            report.append(
                {
                    "sector_id": sec.sector_id,
                    "display_name": sec.display_name,
                    "timeframe": timeframe,
                    "latest_timestamp": latest.timestamp,
                    "observation_mode": latest.observation_mode,
                    "source_id": latest.source_id,
                    "age_hours": age_h,
                    "is_stale": is_stale,
                    "quality_status": "STALE" if is_stale else latest.quality_status,
                }
            )
        return report
