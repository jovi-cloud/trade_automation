"""Read-only research inspection API for QORVEX M2.1 macroeconomic data."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .ingestion import MacroIngestionService
from .models import MacroObservation
from .store import MacroDataStore


class MacroResearchService:
    """Read-only research inspection interface over persisted macro data.

    Designed for research workflows and future regime/intelligence consumers
    without exposing any write or trading-execution side effects.
    """

    def __init__(self, store: MacroDataStore) -> None:
        self._store = store
        self._ingestion = MacroIngestionService(store)

    def get_indicator_catalog(self) -> list[dict[str, Any]]:
        """Return registered indicators enriched with source attribution."""
        rows: list[dict[str, Any]] = []
        for ind in self._store.list_indicators():
            src = self._store.get_source(ind.source_id)
            rows.append(
                {
                    "indicator_id": ind.indicator_id,
                    "name": ind.name,
                    "country": ind.country,
                    "unit": ind.unit,
                    "frequency": ind.frequency,
                    "currency": ind.currency,
                    "expected_lag_days": ind.expected_lag_days,
                    "source_id": ind.source_id,
                    "organisation": src.organisation if src else "UNKNOWN",
                    "licensing_status": src.licensing_status if src else "UNKNOWN",
                    "endpoint_url": src.endpoint_url if src else "",
                }
            )
        return rows

    def get_indicator_history(
        self,
        indicator_id: str,
        *,
        as_of: datetime | str | None = None,
        include_revisions: bool = False,
        include_unknown_release: bool = False,
    ) -> list[MacroObservation]:
        """Return persisted history, optionally causally filtered as of ``as_of``."""
        if as_of is not None:
            return self._ingestion.query_as_of(
                indicator_id,
                as_of,
                include_unknown_release=include_unknown_release,
            )
        return self._store.list_observations(
            indicator_id, latest_only=not include_revisions
        )

    def get_revision_history(self, indicator_id: str) -> list[dict[str, Any]]:
        """Return audit trail of official value revisions for an indicator."""
        conn = self._store.connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM macro_revision_history
                WHERE indicator_id = ?
                ORDER BY revision_timestamp ASC, new_revision_id ASC
                """,
                (indicator_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_freshness_and_quality_summary(self, *, now: datetime | None = None) -> list[dict[str, Any]]:
        """Summarise latest observation, batch health, and quality events per indicator."""
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)

        conn = self._store.connect()
        try:
            summaries: list[dict[str, Any]] = []
            for ind in self._store.list_indicators():
                latest_obs = conn.execute(
                    """
                    SELECT observation_period, publication_timestamp, retrieval_timestamp,
                           value, quality_status, revision_id
                    FROM macro_observations
                    WHERE indicator_id = ? AND is_latest_revision = 1
                    ORDER BY observation_period DESC
                    LIMIT 1
                    """,
                    (ind.indicator_id,),
                ).fetchone()
                last_batch = conn.execute(
                    """
                    SELECT batch_id, status, completed_at, inserted_count, duplicate_count,
                           revision_count, error_detail
                    FROM macro_ingestion_batches
                    WHERE indicator_id = ?
                    ORDER BY started_at DESC
                    LIMIT 1
                    """,
                    (ind.indicator_id,),
                ).fetchone()
                quality_events = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM macro_quality_events
                    WHERE indicator_id = ?
                    """,
                    (ind.indicator_id,),
                ).fetchone()

                retrieval_age_hours: float | None = None
                if latest_obs is not None:
                    ret_dt = datetime.fromisoformat(
                        latest_obs["retrieval_timestamp"].replace("Z", "+00:00")
                    )
                    if ret_dt.tzinfo is None:
                        ret_dt = ret_dt.replace(tzinfo=timezone.utc)
                    retrieval_age_hours = round(
                        (ref_now - ret_dt).total_seconds() / 3600.0, 2
                    )

                summaries.append(
                    {
                        "indicator_id": ind.indicator_id,
                        "source_id": ind.source_id,
                        "latest_observation_period": latest_obs["observation_period"] if latest_obs else None,
                        "latest_publication_timestamp": latest_obs["publication_timestamp"] if latest_obs else None,
                        "latest_value": latest_obs["value"] if latest_obs else None,
                        "latest_quality_status": latest_obs["quality_status"] if latest_obs else "NO_DATA",
                        "retrieval_age_hours": retrieval_age_hours,
                        "last_batch_status": last_batch["status"] if last_batch else "NEVER_RUN",
                        "last_batch_error": last_batch["error_detail"] if last_batch else None,
                        "quality_event_count": int(quality_events["cnt"]) if quality_events else 0,
                    }
                )
            return summaries
        finally:
            conn.close()
