"""Macroeconomic ingestion service, revision tracking, and causal as-of queries."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Iterable, Sequence

from .models import (
    ALL_FREQUENCIES,
    ALL_MACRO_QUALITIES,
    QUALITY_REVISED,
    QUALITY_UNKNOWN_RELEASE,
    RELEASE_UNKNOWN,
    MacroIngestionSummary,
    MacroObservation,
    MacroObservationInput,
    MacroSourceUnavailableError,
    MacroValidationError,
)
from .store import MacroDataStore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_dt(ts: str | datetime) -> datetime:
    if isinstance(ts, datetime):
        dt = ts
    else:
        dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class MacroIngestionService:
    """Validates, deduplicates, versions, and persists official macro observations."""

    def __init__(self, store: MacroDataStore) -> None:
        self._store = store

    def ingest_observations(
        self,
        *,
        source_id: str,
        indicator_id: str,
        observations: Sequence[MacroObservationInput],
        raw_payload: str | bytes = "",
    ) -> MacroIngestionSummary:
        source = self._store.get_source(source_id)
        if source is None:
            raise MacroValidationError(f"Unregistered macro source: {source_id!r}")
        indicator = self._store.get_indicator(indicator_id)
        if indicator is None:
            raise MacroValidationError(f"Unregistered macro indicator: {indicator_id!r}")
        if indicator.source_id != source_id:
            raise MacroValidationError(
                f"Indicator {indicator_id!r} belongs to source {indicator.source_id!r}, not {source_id!r}."
            )

        batch_id = f"mb_{uuid.uuid4().hex[:16]}"
        started_at = _utc_now_iso()
        payload_bytes = raw_payload.encode("utf-8") if isinstance(raw_payload, str) else raw_payload
        checksum = hashlib.sha256(payload_bytes).hexdigest()

        inserted = 0
        duplicates = 0
        revisions = 0

        conn = self._store.connect()
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO macro_ingestion_batches(
                        batch_id, source_id, indicator_id, started_at, status,
                        inserted_count, duplicate_count, revision_count
                    ) VALUES (?, ?, ?, ?, 'STARTED', 0, 0, 0)
                    """,
                    (batch_id, source_id, indicator_id, started_at),
                )

                for item in observations:
                    self._validate_item(item, expected_indicator=indicator)
                    retrieval_ts = _utc_now_iso()
                    pub_ts = item.publication_timestamp.strip() if item.publication_timestamp else RELEASE_UNKNOWN
                    quality = item.quality_status
                    if pub_ts == RELEASE_UNKNOWN:
                        quality = QUALITY_UNKNOWN_RELEASE

                    existing_rows = conn.execute(
                        """
                        SELECT * FROM macro_observations
                        WHERE indicator_id = ? AND observation_period = ?
                        ORDER BY revision_id DESC
                        """,
                        (item.indicator_id, item.observation_period),
                    ).fetchall()

                    if not existing_rows:
                        obs_id = f"obs_{uuid.uuid4().hex[:16]}"
                        conn.execute(
                            """
                            INSERT INTO macro_observations(
                                observation_id, source_id, indicator_id, observation_period,
                                publication_timestamp, retrieval_timestamp, revision_timestamp,
                                value, unit, frequency, currency, source_url,
                                revision_id, quality_status, batch_id, checksum_sha256,
                                is_latest_revision
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, 1)
                            """,
                            (
                                obs_id,
                                source_id,
                                item.indicator_id,
                                item.observation_period,
                                pub_ts,
                                retrieval_ts,
                                item.revision_timestamp,
                                str(item.value),
                                item.unit,
                                item.frequency,
                                item.currency,
                                item.source_url,
                                quality,
                                batch_id,
                                hashlib.sha256(
                                    f"{item.indicator_id}|{item.observation_period}|{item.value}|{pub_ts}".encode("utf-8")
                                ).hexdigest(),
                            ),
                        )
                        inserted += 1
                        if pub_ts == RELEASE_UNKNOWN:
                            conn.execute(
                                """
                                INSERT INTO macro_quality_events(
                                    event_id, source_id, indicator_id, event_type, detail, occurred_at
                                ) VALUES (?, ?, ?, 'UNKNOWN_RELEASE_TIMESTAMP', ?, ?)
                                """,
                                (
                                    f"mqe_{uuid.uuid4().hex[:16]}",
                                    source_id,
                                    item.indicator_id,
                                    f"Period {item.observation_period} stored with UNKNOWN publication_timestamp; excluded from causal as-of queries.",
                                    retrieval_ts,
                                ),
                            )
                        continue

                    latest = existing_rows[0]
                    same_value = Decimal(latest["value"]) == item.value
                    same_pub = latest["publication_timestamp"] == pub_ts
                    same_rev_ts = (latest["revision_timestamp"] or None) == (item.revision_timestamp or None)
                    same_quality = latest["quality_status"] == quality

                    if same_value and same_pub and same_rev_ts and same_quality:
                        duplicates += 1
                        continue

                    new_rev_id = int(latest["revision_id"]) + 1
                    rev_ts = item.revision_timestamp or retrieval_ts
                    rev_quality = quality if quality == QUALITY_REVISED else QUALITY_REVISED
                    obs_id = f"obs_{uuid.uuid4().hex[:16]}"

                    conn.execute(
                        """
                        UPDATE macro_observations
                        SET is_latest_revision = 0
                        WHERE indicator_id = ? AND observation_period = ?
                        """,
                        (item.indicator_id, item.observation_period),
                    )
                    conn.execute(
                        """
                        INSERT INTO macro_observations(
                            observation_id, source_id, indicator_id, observation_period,
                            publication_timestamp, retrieval_timestamp, revision_timestamp,
                            value, unit, frequency, currency, source_url,
                            revision_id, quality_status, batch_id, checksum_sha256,
                            is_latest_revision
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            obs_id,
                            source_id,
                            item.indicator_id,
                            item.observation_period,
                            pub_ts,
                            retrieval_ts,
                            rev_ts,
                            str(item.value),
                            item.unit,
                            item.frequency,
                            item.currency,
                            item.source_url,
                            new_rev_id,
                            rev_quality,
                            batch_id,
                            hashlib.sha256(
                                f"{item.indicator_id}|{item.observation_period}|{item.value}|{pub_ts}|{new_rev_id}".encode("utf-8")
                            ).hexdigest(),
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO macro_revision_history(
                            history_id, indicator_id, observation_period,
                            old_revision_id, new_revision_id, old_value, new_value,
                            revision_timestamp, batch_id, recorded_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"mrev_{uuid.uuid4().hex[:16]}",
                            item.indicator_id,
                            item.observation_period,
                            int(latest["revision_id"]),
                            new_rev_id,
                            str(latest["value"]),
                            str(item.value),
                            rev_ts,
                            batch_id,
                            retrieval_ts,
                        ),
                    )
                    revisions += 1

                conn.execute(
                    """
                    UPDATE macro_ingestion_batches
                    SET completed_at = ?, status = 'SUCCEEDED',
                        inserted_count = ?, duplicate_count = ?, revision_count = ?
                    WHERE batch_id = ?
                    """,
                    (_utc_now_iso(), inserted, duplicates, revisions, batch_id),
                )
        finally:
            conn.close()

        return MacroIngestionSummary(
            batch_id=batch_id,
            source_id=source_id,
            indicator_id=indicator_id,
            status="SUCCEEDED",
            inserted_count=inserted,
            duplicate_count=duplicates,
            revision_count=revisions,
        )

    def ingest_from_payload(
        self,
        *,
        adapter,
        indicator_id: str,
        raw_payload: str | bytes,
        source_url: str | None = None,
    ) -> MacroIngestionSummary:
        """Parse and ingest a payload with failure recording and recovery."""
        try:
            items = adapter.parse_payload(
                raw_payload, indicator_id=indicator_id, source_url=source_url
            )
            return self.ingest_observations(
                source_id=adapter.source_id,
                indicator_id=indicator_id,
                observations=items,
                raw_payload=raw_payload,
            )
        except (MacroValidationError, MacroSourceUnavailableError) as exc:
            return self._record_failed_batch(
                source_id=adapter.source_id,
                indicator_id=indicator_id,
                error_detail=str(exc),
                raw_payload=raw_payload,
            )

    def ingest_live(
        self,
        *,
        adapter,
        indicator_id: str,
        timeout_seconds: float = 10.0,
    ) -> MacroIngestionSummary:
        """Attempt live ingestion; fail closed and record batch failure if unavailable."""
        try:
            items = adapter.fetch_live(
                indicator_id=indicator_id, timeout_seconds=timeout_seconds
            )
            return self.ingest_observations(
                source_id=adapter.source_id,
                indicator_id=indicator_id,
                observations=items,
            )
        except (MacroSourceUnavailableError, MacroValidationError) as exc:
            return self._record_failed_batch(
                source_id=adapter.source_id,
                indicator_id=indicator_id,
                error_detail=str(exc),
                raw_payload="",
            )

    def detect_missing_periods(
        self,
        indicator_id: str,
        expected_periods: Iterable[str],
    ) -> list[str]:
        """Detect missing expected observation periods without fabricating values."""
        indicator = self._store.get_indicator(indicator_id)
        if indicator is None:
            raise MacroValidationError(f"Unregistered macro indicator: {indicator_id!r}")
        existing = {
            obs.observation_period
            for obs in self._store.list_observations(indicator_id, latest_only=True)
        }
        missing = sorted(p for p in expected_periods if p not in existing)
        if missing:
            self._store.record_quality_event(
                source_id=indicator.source_id,
                indicator_id=indicator_id,
                event_type="MISSING_PERIODS",
                detail=f"Missing {len(missing)} expected period(s): {', '.join(missing[:10])}",
            )
        return missing

    def query_as_of(
        self,
        indicator_id: str,
        as_of: datetime | str,
        *,
        include_unknown_release: bool = False,
    ) -> list[MacroObservation]:
        """Return point-in-time observations known at or before ``as_of``.

        Prevents look-ahead bias:
        - Observations whose initial ``publication_timestamp`` is after ``as_of``
          are excluded.
        - Observations with ``publication_timestamp == 'UNKNOWN'`` are excluded
          unless ``include_unknown_release=True``.
        - For revised observations, only revisions with
          ``effective_timestamp <= as_of`` are eligible, returning the latest
          eligible revision as of ``as_of``.
        """
        cutoff = _parse_dt(as_of)
        all_revisions = self._store.list_observations(indicator_id, latest_only=False)
        best_by_period: dict[str, MacroObservation] = {}

        for obs in all_revisions:
            if obs.publication_timestamp == RELEASE_UNKNOWN:
                if not include_unknown_release:
                    continue
                eff_dt = _parse_dt(obs.retrieval_timestamp)
            else:
                pub_dt = _parse_dt(obs.publication_timestamp)
                if pub_dt > cutoff:
                    continue
                eff_dt = _parse_dt(obs.revision_timestamp) if obs.revision_timestamp else pub_dt

            if eff_dt > cutoff:
                continue

            current = best_by_period.get(obs.observation_period)
            if current is None or obs.revision_id > current.revision_id:
                best_by_period[obs.observation_period] = obs

        return sorted(best_by_period.values(), key=lambda o: o.observation_period)

    def _validate_item(self, item: MacroObservationInput, *, expected_indicator) -> None:
        if item.indicator_id != expected_indicator.indicator_id:
            raise MacroValidationError(
                f"Observation indicator_id {item.indicator_id!r} != {expected_indicator.indicator_id!r}."
            )
        if not item.observation_period.strip():
            raise MacroValidationError("observation_period must not be empty.")
        if item.unit != expected_indicator.unit:
            raise MacroValidationError(
                f"Unit mismatch for {item.indicator_id}: got {item.unit!r}, expected {expected_indicator.unit!r}."
            )
        if item.frequency not in ALL_FREQUENCIES or item.frequency != expected_indicator.frequency:
            raise MacroValidationError(
                f"Frequency mismatch for {item.indicator_id}: got {item.frequency!r}, expected {expected_indicator.frequency!r}."
            )
        if item.quality_status not in ALL_MACRO_QUALITIES:
            raise MacroValidationError(f"Unsupported quality_status: {item.quality_status!r}")
        if not item.source_url.strip():
            raise MacroValidationError("source_url must not be empty.")
        if item.publication_timestamp != RELEASE_UNKNOWN:
            _parse_dt(item.publication_timestamp)
        if item.revision_timestamp is not None:
            _parse_dt(item.revision_timestamp)

    def _record_failed_batch(
        self,
        *,
        source_id: str,
        indicator_id: str,
        error_detail: str,
        raw_payload: str | bytes,
    ) -> MacroIngestionSummary:
        batch_id = f"mb_{uuid.uuid4().hex[:16]}"
        now = _utc_now_iso()
        payload_bytes = raw_payload.encode("utf-8") if isinstance(raw_payload, str) else raw_payload
        checksum = hashlib.sha256(payload_bytes).hexdigest()
        conn = self._store.connect()
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO macro_ingestion_batches(
                        batch_id, source_id, indicator_id, started_at, completed_at,
                        status, inserted_count, duplicate_count,
                        revision_count, error_detail
                    ) VALUES (?, ?, ?, ?, ?, 'FAILED', 0, 0, 0, ?)
                    """,
                    (batch_id, source_id, indicator_id, now, now, error_detail),
                )
                conn.execute(
                    """
                    INSERT INTO macro_quality_events(
                        event_id, source_id, indicator_id, event_type, detail, occurred_at
                    ) VALUES (?, ?, ?, 'INGESTION_FAILED', ?, ?)
                    """,
                    (f"mqe_{uuid.uuid4().hex[:16]}", source_id, indicator_id, error_detail, now),
                )
        finally:
            conn.close()
        return MacroIngestionSummary(
            batch_id=batch_id,
            source_id=source_id,
            indicator_id=indicator_id,
            status="FAILED",
            inserted_count=0,
            duplicate_count=0,
            revision_count=0,
            error_detail=error_detail,
        )
