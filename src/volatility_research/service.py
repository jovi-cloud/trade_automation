"""Read-only research inspection API and permission gate for QORVEX M2.3."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence

from .analytics import (
    align_vix_and_realised,
    analyze_vix_series,
    compute_realised_volatility,
    run_chronological_validation,
)
from .models import (
    PERM_AVAILABLE_AND_AUTHORISED,
    QUALITY_MISSING_DATA,
    QUALITY_STALE,
    OhlcBar,
    VolatilityDataUnavailableError,
    VolatilitySourcePermission,
)
from .store import VolatilityResearchStore


class VolatilityResearchService:
    """Read-only research inspection interface over India VIX and NIFTY realised vol."""

    def __init__(self, store: VolatilityResearchStore) -> None:
        self._store = store

    def get_source_permissions(self) -> list[VolatilitySourcePermission]:
        return self._store.list_source_permissions()

    def assert_vix_source_authorised(self, source_id: str) -> VolatilitySourcePermission:
        """Fail closed unless India VIX source is explicitly AVAILABLE_AND_AUTHORISED."""
        for perm in self._store.list_source_permissions():
            if perm.source_id == source_id:
                if perm.permission_status != PERM_AVAILABLE_AND_AUTHORISED:
                    raise VolatilityDataUnavailableError(
                        f"India VIX source {source_id!r} is not authorised for automated ingestion "
                        f"(status={perm.permission_status}): {perm.notes}"
                    )
                return perm
        raise VolatilityDataUnavailableError(f"Unknown India VIX source: {source_id!r}")

    def get_vix_analytics(
        self,
        *,
        instrument: str = "INDIA VIX",
        timeframe: str = "1d",
        as_of: datetime | str | None = None,
        rolling_window: int = 5,
        allow_synthetic: bool = False,
    ) -> list[Any]:
        obs = self._store.list_vix_observations(
            instrument=instrument,
            timeframe=timeframe,
            as_of=as_of,
            allow_synthetic=allow_synthetic,
        )
        return analyze_vix_series(obs, rolling_window=rolling_window)

    def get_realised_volatility_report(
        self,
        bars: Sequence[OhlcBar],
        *,
        window: int = 14,
        trading_days_per_year: int = 252,
        bars_per_day: int = 1,
    ) -> list[Any]:
        return compute_realised_volatility(
            bars,
            window=window,
            trading_days_per_year=trading_days_per_year,
            bars_per_day=bars_per_day,
        )

    def get_combined_volatility_report(
        self,
        bars: Sequence[OhlcBar],
        *,
        instrument: str = "INDIA VIX",
        timeframe: str = "1d",
        as_of: datetime | str | None = None,
        realised_window: int = 14,
        rolling_vix_window: int = 5,
        trading_days_per_year: int = 252,
        bars_per_day: int = 1,
        allow_synthetic: bool = False,
    ) -> dict[str, Any]:
        filtered_bars = bars
        if as_of is not None:
            cutoff = (
                as_of
                if isinstance(as_of, datetime)
                else datetime.fromisoformat(str(as_of).strip().replace("Z", "+00:00"))
            )
            if cutoff.tzinfo is None:
                cutoff = cutoff.replace(tzinfo=timezone.utc)
            filtered_bars = [
                b for b in bars
                if (
                    datetime.fromisoformat(b.timestamp.replace("Z", "+00:00")).replace(tzinfo=timezone.utc)
                    if datetime.fromisoformat(b.timestamp.replace("Z", "+00:00")).tzinfo is None
                    else datetime.fromisoformat(b.timestamp.replace("Z", "+00:00"))
                ) <= cutoff
            ]

        vix_pts = self.get_vix_analytics(
            instrument=instrument,
            timeframe=timeframe,
            as_of=as_of,
            rolling_window=rolling_vix_window,
            allow_synthetic=allow_synthetic,
        )
        realised_pts = self.get_realised_volatility_report(
            filtered_bars,
            window=realised_window,
            trading_days_per_year=trading_days_per_year,
            bars_per_day=bars_per_day,
        )
        combined = align_vix_and_realised(vix_pts, realised_pts, filtered_bars)
        validation = run_chronological_validation(combined)
        return {
            "vix_points": vix_pts,
            "realised_points": realised_pts,
            "combined": combined,
            "validation": validation,
        }

    def get_freshness_and_quality_report(
        self,
        *,
        instrument: str = "INDIA VIX",
        timeframe: str = "1d",
        now: datetime | None = None,
        stale_after_hours: float = 48.0,
        allow_synthetic: bool = False,
    ) -> dict[str, Any]:
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)

        obs = self._store.list_vix_observations(
            instrument=instrument,
            timeframe=timeframe,
            allow_synthetic=allow_synthetic,
        )
        if not obs:
            return {
                "instrument": instrument,
                "timeframe": timeframe,
                "latest_timestamp": None,
                "data_classification": None,
                "source_id": None,
                "age_hours": None,
                "is_stale": True,
                "quality_status": QUALITY_MISSING_DATA,
            }

        latest = obs[-1]
        dt = datetime.fromisoformat(latest.observation_timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_h = round((ref_now - dt).total_seconds() / 3600.0, 2)
        is_stale = age_h > stale_after_hours
        return {
            "instrument": instrument,
            "timeframe": timeframe,
            "latest_timestamp": latest.observation_timestamp,
            "data_classification": latest.data_classification,
            "source_id": latest.source_id,
            "age_hours": age_h,
            "is_stale": is_stale,
            "quality_status": QUALITY_STALE if is_stale else latest.quality_status,
        }
