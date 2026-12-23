"""SQLite WAL persistence store and Source Registry for QORVEX Knowledge Library."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time
import uuid

from src.knowledge_library.models import (
    ALL_SOURCE_CATEGORIES,
    ALL_SOURCE_STATUSES,
    ALL_VERIFICATION_STATUSES,
    SOURCE_ACTIVE,
    VERIFICATION_UNVERIFIED,
    KnowledgeLibraryError,
    KnowledgeSource,
)

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS knowledge_sources (
        source_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        author_or_org TEXT NOT NULL,
        publication_date TEXT NOT NULL,
        document_type TEXT NOT NULL,
        publisher TEXT NOT NULL,
        source_location TEXT NOT NULL,
        source_category TEXT NOT NULL,
        licensing_status TEXT NOT NULL,
        retrieval_date TEXT NOT NULL,
        document_version TEXT NOT NULL,
        verification_status TEXT NOT NULL,
        content_checksum TEXT,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_documents (
        document_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        document_version TEXT NOT NULL,
        file_name TEXT NOT NULL,
        document_type TEXT NOT NULL,
        checksum_sha256 TEXT NOT NULL,
        page_count INTEGER NOT NULL,
        lifecycle_state TEXT NOT NULL,
        ingested_at TEXT NOT NULL,
        UNIQUE(source_id, checksum_sha256)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_chunks (
        chunk_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        document_version TEXT NOT NULL,
        chunk_index INTEGER NOT NULL,
        page_number INTEGER,
        section_ref TEXT,
        text TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_claims (
        claim_id TEXT PRIMARY KEY,
        concept TEXT NOT NULL,
        explanation TEXT NOT NULL,
        epistemic_category TEXT NOT NULL,
        source_ids_json TEXT NOT NULL,
        page_ref TEXT,
        section_ref TEXT,
        extraction_method TEXT NOT NULL,
        created_at TEXT NOT NULL,
        review_status TEXT NOT NULL,
        version INTEGER NOT NULL,
        limitations TEXT,
        submitted_by TEXT,
        is_ai_generated INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_citations (
        citation_id TEXT PRIMARY KEY,
        claim_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        document_id TEXT,
        page_ref TEXT,
        section_ref TEXT,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_reviews (
        review_id TEXT PRIMARY KEY,
        claim_id TEXT NOT NULL,
        from_state TEXT NOT NULL,
        to_state TEXT NOT NULL,
        reviewer TEXT NOT NULL,
        reviewer_type TEXT NOT NULL,
        reason TEXT NOT NULL,
        reviewed_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_contradictions (
        contradiction_id TEXT PRIMARY KEY,
        claim_a_id TEXT NOT NULL,
        claim_b_id TEXT NOT NULL,
        description TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_ingestion_failures (
        failure_id TEXT PRIMARY KEY,
        source_id TEXT,
        file_name TEXT NOT NULL,
        error_type TEXT NOT NULL,
        error_detail TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """,
)


class KnowledgeLibraryStore:
    """Persistent SQLite WAL store for Knowledge Sources, Documents, Chunks, Claims, and Governance."""

    def __init__(
        self,
        db_path: Path,
        *,
        wal_max_retries: int = 10,
        wal_retry_delay_seconds: float = 0.05,
    ) -> None:
        self._db_path = Path(db_path)
        self._wal_max_retries = max(1, int(wal_max_retries))
        self._wal_retry_delay_seconds = max(0.0, float(wal_retry_delay_seconds))
        self._init_db()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        last_err: Exception | None = None
        for attempt in range(self._wal_max_retries):
            try:
                with closing(self.connect()) as conn, conn:
                    mode_row = conn.execute("PRAGMA journal_mode").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        res = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                        if not res or str(res[0]).lower() != "wal":
                            raise KnowledgeLibraryError(f"failed_to_enable_wal_mode:{res}")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                return
            except sqlite3.OperationalError as exc:
                last_err = exc
                if "locked" not in str(exc).lower() or attempt == self._wal_max_retries - 1:
                    raise KnowledgeLibraryError(
                        f"wal_init_failed_after_{attempt + 1}_attempts:{exc}"
                    ) from exc
                if self._wal_retry_delay_seconds > 0:
                    time.sleep(self._wal_retry_delay_seconds)
        if last_err is not None:
            raise KnowledgeLibraryError(f"wal_init_failed:{last_err}") from last_err

    def register_source(
        self,
        *,
        title: str,
        author_or_org: str,
        publication_date: str,
        document_type: str,
        publisher: str,
        source_location: str,
        source_category: str,
        licensing_status: str,
        retrieval_date: str,
        document_version: str = "1.0",
        verification_status: str = VERIFICATION_UNVERIFIED,
        content_checksum: str | None = None,
        status: str = SOURCE_ACTIVE,
        source_id: str | None = None,
    ) -> KnowledgeSource:
        if not title.strip() or not author_or_org.strip() or not licensing_status.strip():
            raise KnowledgeLibraryError("title, author_or_org, and licensing_status are required")
        if source_category not in ALL_SOURCE_CATEGORIES:
            raise KnowledgeLibraryError(f"unsupported_source_category:{source_category}")
        if verification_status not in ALL_VERIFICATION_STATUSES:
            raise KnowledgeLibraryError(f"unsupported_verification_status:{verification_status}")
        if status not in ALL_SOURCE_STATUSES:
            raise KnowledgeLibraryError(f"unsupported_source_status:{status}")

        sid = source_id or f"src-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_sources (
                    source_id, title, author_or_org, publication_date, document_type,
                    publisher, source_location, source_category, licensing_status,
                    retrieval_date, document_version, verification_status,
                    content_checksum, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    title.strip(),
                    author_or_org.strip(),
                    publication_date.strip(),
                    document_type.strip(),
                    publisher.strip(),
                    source_location.strip(),
                    source_category,
                    licensing_status.strip(),
                    retrieval_date.strip(),
                    document_version.strip(),
                    verification_status,
                    content_checksum,
                    status,
                    now_iso,
                ),
            )
        return self.get_source(sid)  # type: ignore[return-value]

    @staticmethod
    def _row_to_source(row: sqlite3.Row) -> KnowledgeSource:
        return KnowledgeSource(
            source_id=str(row["source_id"]),
            title=str(row["title"]),
            author_or_org=str(row["author_or_org"]),
            publication_date=str(row["publication_date"]),
            document_type=str(row["document_type"]),
            publisher=str(row["publisher"]),
            source_location=str(row["source_location"]),
            source_category=str(row["source_category"]),
            licensing_status=str(row["licensing_status"]),
            retrieval_date=str(row["retrieval_date"]),
            document_version=str(row["document_version"]),
            verification_status=str(row["verification_status"]),
            content_checksum=row["content_checksum"],
            status=str(row["status"]),
            created_at=str(row["created_at"]),
        )

    def get_source(self, source_id: str) -> KnowledgeSource | None:
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_sources WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        return self._row_to_source(row) if row is not None else None

    def list_sources(self, *, source_category: str | None = None) -> list[KnowledgeSource]:
        q = "SELECT * FROM knowledge_sources"
        params: list[str] = []
        if source_category is not None:
            q += " WHERE source_category = ?"
            params.append(source_category)
        q += " ORDER BY created_at ASC"
        with closing(self.connect()) as conn:
            rows = conn.execute(q, tuple(params)).fetchall()
        return [self._row_to_source(r) for r in rows]

    def update_source_status(self, source_id: str, status: str) -> None:
        if status not in ALL_SOURCE_STATUSES:
            raise KnowledgeLibraryError(f"unsupported_source_status:{status}")
        with closing(self.connect()) as conn, conn:
            cur = conn.execute(
                "UPDATE knowledge_sources SET status = ? WHERE source_id = ?",
                (status, source_id),
            )
            if cur.rowcount == 0:
                raise KnowledgeLibraryError(f"source_not_found:{source_id}")

    def list_ingestion_failures(self) -> list[dict[str, str]]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_ingestion_failures ORDER BY occurred_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]
