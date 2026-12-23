"""Independent SQLite WAL store for QORVEX M2.3 Volatility Research."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import time
import uuid
from typing import Iterable

from .models import (
    ALL_DATA_CLASSIFICATIONS,
    ALL_PERMISSION_STATUSES,
    ALL_QUALITY_STATUSES,
    CLASS_SYNTHETIC_TEST_FIXTURE,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    VixObservation,
    VolatilityResearchError,
    VolatilitySourcePermission,
    VolatilityValidationError,
)


DEFAULT_VIX_SOURCE_PERMISSIONS: tuple[VolatilitySourcePermission, ...] = (
    VolatilitySourcePermission(
        source_id="KITE_INDIA_VIX",
        source_name="Zerodha Kite Connect NSE:INDIA VIX Index Feed",
        access_method="AUTHENTICATED_BROKER_API",
        permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        notes="Accessible as NSE index token without NFO; permanent storage and historical replay clarification PENDING_ZERODHA.",
    ),
    VolatilitySourcePermission(
        source_id="NSE_PUBLIC_INDIA_VIX",
        source_name="NSE India / NSE Indices Public India VIX Display",
        access_method="PUBLIC_WEB_PORTAL",
        permission_status=PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
        notes="Publicly viewable only; automated scraping or permanent redistribution is not authorised.",
    ),
    VolatilitySourcePermission(
        source_id="NSE_INDICES_VIX_LICENSED",
        source_name="NSE Indices Limited Licensed Historical India VIX Feed",
        access_method="COMMERCIAL_LICENSE_FEED",
        permission_status=PERM_PAID_SUBSCRIPTION_REQUIRED,
        notes="Requires commercial subscription with NSE Indices Limited.",
    ),
)


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS volatility_source_permissions (
        source_id TEXT PRIMARY KEY,
        source_name TEXT NOT NULL,
        access_method TEXT NOT NULL,
        permission_status TEXT NOT NULL,
        notes TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS vix_observations (
        observation_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        instrument TEXT NOT NULL,
        observation_timestamp TEXT NOT NULL,
        retrieval_timestamp TEXT NOT NULL,
        timeframe TEXT NOT NULL,
        vix_value TEXT NOT NULL,
        data_classification TEXT NOT NULL,
        quality_status TEXT NOT NULL,
        provenance TEXT NOT NULL,
        revision_id INTEGER NOT NULL DEFAULT 1,
        is_latest_revision INTEGER NOT NULL DEFAULT 1,
        UNIQUE(instrument, timeframe, observation_timestamp, data_classification, revision_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS volatility_quality_events (
        event_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        instrument TEXT NOT NULL,
        event_type TEXT NOT NULL,
        detail TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """,
)


def _normalize_iso(ts: str | datetime) -> str:
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class VolatilityResearchStore:
    """Independent SQLite WAL store for India VIX and volatility research."""

    def __init__(
        self,
        db_path: Path,
        *,
        wal_max_retries: int = 10,
        wal_retry_delay_seconds: float = 0.05,
        seed_defaults: bool = True,
    ) -> None:
        self._db_path = Path(db_path)
        self._wal_max_retries = max(1, int(wal_max_retries))
        self._wal_retry_delay_seconds = max(0.0, float(wal_retry_delay_seconds))
        self._init_db()
        if seed_defaults:
            for perm in DEFAULT_VIX_SOURCE_PERMISSIONS:
                self.register_source_permission(perm)

    def connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        for attempt in range(self._wal_max_retries):
            try:
                with closing(self.connect()) as conn, conn:
                    mode_row = conn.execute("PRAGMA journal_mode").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        res = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                        if not res or str(res[0]).lower() != "wal":
                            raise VolatilityResearchError(f"failed_to_enable_wal:{res}")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == self._wal_max_retries - 1:
                    raise VolatilityResearchError(f"volatility_wal_init_failed:{exc}") from exc
                if self._wal_retry_delay_seconds > 0:
                    time.sleep(self._wal_retry_delay_seconds)

    def register_source_permission(self, perm: VolatilitySourcePermission) -> None:
        if perm.permission_status not in ALL_PERMISSION_STATUSES:
            raise VolatilityValidationError(f"Invalid permission_status: {perm.permission_status!r}")
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO volatility_source_permissions (
                    source_id, source_name, access_method, permission_status, notes
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (perm.source_id, perm.source_name, perm.access_method, perm.permission_status, perm.notes),
            )

    def list_source_permissions(self) -> list[VolatilitySourcePermission]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM volatility_source_permissions ORDER BY source_id ASC").fetchall()
        return [
            VolatilitySourcePermission(
                source_id=str(r["source_id"]),
                source_name=str(r["source_name"]),
                access_method=str(r["access_method"]),
                permission_status=str(r["permission_status"]),
                notes=str(r["notes"]),
            )
            for r in rows
        ]

    def ingest_vix_observations(self, observations: Iterable[VixObservation]) -> dict[str, int]:
        items = list(observations)
        if not items:
            return {"inserted": 0, "duplicates": 0, "revisions": 0}

        inserted = 0
        duplicates = 0
        revisions = 0

        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            for obs in items:
                if obs.data_classification not in ALL_DATA_CLASSIFICATIONS:
                    raise VolatilityValidationError(f"Invalid data_classification: {obs.data_classification!r}")
                if obs.quality_status not in ALL_QUALITY_STATUSES:
                    raise VolatilityValidationError(f"Invalid quality_status: {obs.quality_status!r}")
                if obs.vix_value <= 0:
                    raise VolatilityValidationError(f"VIX value must be positive: {obs.vix_value}")
                obs_ts = _normalize_iso(obs.observation_timestamp)
                ret_ts = _normalize_iso(obs.retrieval_timestamp)

                existing = conn.execute(
                    """
                    SELECT * FROM vix_observations
                    WHERE instrument = ? AND timeframe = ? AND observation_timestamp = ? AND data_classification = ?
                    ORDER BY revision_id DESC
                    """,
                    (obs.instrument, obs.timeframe, obs_ts, obs.data_classification),
                ).fetchall()

                if not existing:
                    conn.execute(
                        """
                        INSERT INTO vix_observations (
                            observation_id, source_id, instrument, observation_timestamp,
                            retrieval_timestamp, timeframe, vix_value, data_classification,
                            quality_status, provenance, revision_id, is_latest_revision
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1)
                        """,
                        (
                            f"vix_{uuid.uuid4().hex[:16]}",
                            obs.source_id,
                            obs.instrument,
                            obs_ts,
                            ret_ts,
                            obs.timeframe,
                            str(obs.vix_value),
                            obs.data_classification,
                            obs.quality_status,
                            obs.provenance,
                        ),
                    )
                    inserted += 1
                    continue

                latest = existing[0]
                if Decimal(str(latest["vix_value"])) == obs.vix_value and latest["quality_status"] == obs.quality_status:
                    duplicates += 1
                    continue

                new_rev = int(latest["revision_id"]) + 1
                conn.execute(
                    """
                    UPDATE vix_observations
                    SET is_latest_revision = 0
                    WHERE instrument = ? AND timeframe = ? AND observation_timestamp = ? AND data_classification = ?
                    """,
                    (obs.instrument, obs.timeframe, obs_ts, obs.data_classification),
                )
                conn.execute(
                    """
                    INSERT INTO vix_observations (
                        observation_id, source_id, instrument, observation_timestamp,
                        retrieval_timestamp, timeframe, vix_value, data_classification,
                        quality_status, provenance, revision_id, is_latest_revision
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        f"vix_{uuid.uuid4().hex[:16]}",
                        obs.source_id,
                        obs.instrument,
                        obs_ts,
                        ret_ts,
                        obs.timeframe,
                        str(obs.vix_value),
                        obs.data_classification,
                        obs.quality_status,
                        obs.provenance,
                        new_rev,
                    ),
                )
                revisions += 1
        return {"inserted": inserted, "duplicates": duplicates, "revisions": revisions}

    def list_vix_observations(
        self,
        *,
        instrument: str = "INDIA VIX",
        timeframe: str = "1d",
        as_of: datetime | str | None = None,
        allow_synthetic: bool = False,
        data_classification: str | None = None,
    ) -> list[VixObservation]:
        q = "SELECT * FROM vix_observations WHERE instrument = ? AND timeframe = ? AND is_latest_revision = 1"
        params: list[object] = [instrument, timeframe]
        if data_classification is not None:
            q += " AND data_classification = ?"
            params.append(data_classification)
        elif not allow_synthetic:
            q += " AND data_classification != ?"
            params.append(CLASS_SYNTHETIC_TEST_FIXTURE)
        q += " ORDER BY observation_timestamp ASC"

        with closing(self.connect()) as conn:
            rows = conn.execute(q, params).fetchall()

        cutoff: datetime | None = None
        if as_of is not None:
            cutoff = datetime.fromisoformat(_normalize_iso(as_of))

        results: list[VixObservation] = []
        for r in rows:
            ts_str = str(r["observation_timestamp"])
            if cutoff is not None:
                dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt > cutoff:
                    continue
            results.append(
                VixObservation(
                    source_id=str(r["source_id"]),
                    instrument=str(r["instrument"]),
                    observation_timestamp=ts_str,
                    retrieval_timestamp=str(r["retrieval_timestamp"]),
                    timeframe=str(r["timeframe"]),
                    vix_value=Decimal(str(r["vix_value"])),
                    data_classification=str(r["data_classification"]),
                    quality_status=str(r["quality_status"]),
                    provenance=str(r["provenance"]),
                    revision_id=int(r["revision_id"]),
                    is_latest_revision=bool(int(r["is_latest_revision"])),
                )
            )
        return results

    def record_quality_event(
        self, *, source_id: str, instrument: str, event_type: str, detail: str
    ) -> None:
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO volatility_quality_events (
                    event_id, source_id, instrument, event_type, detail, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"vqe_{uuid.uuid4().hex[:16]}",
                    source_id,
                    instrument,
                    event_type,
                    detail,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
