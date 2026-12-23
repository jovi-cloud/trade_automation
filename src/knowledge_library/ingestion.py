"""Local authorised PDF & text document ingestion with page provenance and checksums."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import uuid
import zlib

from src.knowledge_library.models import (
    SOURCE_WITHDRAWN,
    STATE_INGESTED,
    DuplicateDocumentError,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeIngestionError,
)
from src.knowledge_library.store import KnowledgeLibraryStore


def _extract_pdf_pages_fallback(raw: bytes) -> list[str]:
    """Primary pypdf extractor with documented pure-Python fallback if pypdf is absent."""
    if not raw.lstrip().startswith(b"%PDF"):
        raise KnowledgeIngestionError("malformed_pdf_missing_header")
    if b"/Encrypt" in raw:
        raise KnowledgeIngestionError("encrypted_pdf_not_readable")

    # Primary extractor: pypdf (handles FlateDecode, multi-page, XRef/ToUnicode)
    try:
        import io
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted:
            raise KnowledgeIngestionError("encrypted_pdf_not_readable")
        if len(reader.pages) == 0:
            raise KnowledgeIngestionError("pdf_no_pages")
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
        if not any(pages):
            raise KnowledgeIngestionError("pdf_no_extractable_text")
        return pages
    except ImportError:
        pass
    except KnowledgeIngestionError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise KnowledgeIngestionError(f"pdf_parse_failed:{type(exc).__name__}") from exc

    # Documented fallback only if pypdf is unavailable (limitations: regex stream parser)
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", raw, flags=re.DOTALL)
    if not streams:
        raise KnowledgeIngestionError("malformed_pdf_no_streams")

    pages: list[str] = []
    for st in streams:
        data = st
        try:
            data = zlib.decompress(st)
        except zlib.error:
            pass
        # Extract literal strings inside PDF text operators (Tj / TJ)
        if b"Tj" not in data and b"TJ" not in data and b"BT" not in data:
            continue
        tokens = re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", data)
        decoded = " ".join(
            t.decode("latin-1", errors="ignore")
            .replace("\\(", "(")
            .replace("\\)", ")")
            .replace("\\\\", "\\")
            for t in tokens
        ).strip()
        if decoded:
            pages.append(decoded)

    if not pages:
        raise KnowledgeIngestionError("pdf_no_extractable_text")
    return pages


def _extract_text_pages(path: Path, raw: bytes) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_pages_fallback(raw)
    if suffix in {".txt", ".md"}:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise KnowledgeIngestionError(f"unreadable_text_encoding:{exc}") from exc
        if not text.strip():
            raise KnowledgeIngestionError("empty_text_document")
        # Split explicit form-feed pages if present, else treat as 1 page
        pages = [p.strip() for p in text.split("\f") if p.strip()]
        return pages or [text.strip()]
    raise KnowledgeIngestionError(f"unsupported_file_extension:{suffix}")


def _chunk_page(text: str, *, max_chars: int = 800) -> list[tuple[str | None, str]]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        return []
    chunks: list[tuple[str | None, str]] = []
    current_sec: str | None = None
    buf = ""
    for para in paragraphs:
        first_line = para.splitlines()[0].strip()
        if first_line.startswith("#") or re.match(r"^(Section|Chapter)\s+\d+", first_line, re.I):
            current_sec = first_line.lstrip("# ").strip()[:120]
        if buf and len(buf) + len(para) + 2 > max_chars:
            chunks.append((current_sec, buf))
            buf = para
        else:
            buf = f"{buf}\n\n{para}".strip() if buf else para
    if buf:
        chunks.append((current_sec, buf))
    return chunks


class DocumentIngestionService:
    """Ingests authorised local PDF/TXT/MD documents into KnowledgeLibraryStore."""

    def __init__(self, store: KnowledgeLibraryStore) -> None:
        self._store = store

    def _log_failure(self, *, source_id: str | None, file_name: str, err: Exception) -> None:
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_ingestion_failures (
                    failure_id, source_id, file_name, error_type, error_detail, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"fail-{uuid.uuid4().hex[:12]}",
                    source_id,
                    file_name,
                    type(err).__name__,
                    str(err),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def ingest_file(
        self,
        *,
        source_id: str,
        file_path: Path,
        document_version: str = "1.0",
    ) -> KnowledgeDocument:
        path = Path(file_path)
        src = self._store.get_source(source_id)
        if src is None:
            err = KnowledgeIngestionError(f"source_not_registered:{source_id}")
            self._log_failure(source_id=source_id, file_name=path.name, err=err)
            raise err
        if src.status == SOURCE_WITHDRAWN:
            err = KnowledgeIngestionError(f"source_withdrawn:{source_id}")
            self._log_failure(source_id=source_id, file_name=path.name, err=err)
            raise err
        if not path.exists() or not path.is_file():
            err = KnowledgeIngestionError(f"file_not_found:{path}")
            self._log_failure(source_id=source_id, file_name=path.name, err=err)
            raise err

        raw = path.read_bytes()
        checksum = hashlib.sha256(raw).hexdigest()

        with closing(self._store.connect()) as conn:
            dup = conn.execute(
                "SELECT document_id FROM knowledge_documents WHERE source_id = ? AND checksum_sha256 = ?",
                (source_id, checksum),
            ).fetchone()
            if dup is not None:
                raise DuplicateDocumentError(
                    f"duplicate_document:source_id={source_id}:checksum={checksum[:12]}"
                )

        try:
            pages = _extract_text_pages(path, raw)
        except KnowledgeIngestionError as err:
            self._log_failure(source_id=source_id, file_name=path.name, err=err)
            raise

        doc_id = f"doc-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        doc_type = path.suffix.lstrip(".").upper() or "TEXT"

        chunks: list[KnowledgeChunk] = []
        idx = 0
        for page_num, page_text in enumerate(pages, start=1):
            for sec_ref, chunk_text in _chunk_page(page_text):
                chunks.append(
                    KnowledgeChunk(
                        chunk_id=f"chk-{uuid.uuid4().hex[:12]}",
                        document_id=doc_id,
                        source_id=source_id,
                        document_version=document_version.strip(),
                        chunk_index=idx,
                        page_number=page_num,
                        section_ref=sec_ref,
                        text=chunk_text,
                    )
                )
                idx += 1

        if not chunks:
            err = KnowledgeIngestionError("no_chunks_extracted")
            self._log_failure(source_id=source_id, file_name=path.name, err=err)
            raise err

        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_documents (
                    document_id, source_id, document_version, file_name, document_type,
                    checksum_sha256, page_count, lifecycle_state, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    source_id,
                    document_version.strip(),
                    path.name,
                    doc_type,
                    checksum,
                    len(pages),
                    STATE_INGESTED,
                    now_iso,
                ),
            )
            for c in chunks:
                conn.execute(
                    """
                    INSERT INTO knowledge_chunks (
                        chunk_id, document_id, source_id, document_version,
                        chunk_index, page_number, section_ref, text
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c.chunk_id,
                        c.document_id,
                        c.source_id,
                        c.document_version,
                        c.chunk_index,
                        c.page_number,
                        c.section_ref,
                        c.text,
                    ),
                )
            conn.execute(
                "UPDATE knowledge_sources SET content_checksum = ?, document_version = ? WHERE source_id = ?",
                (checksum, document_version.strip(), source_id),
            )

        return KnowledgeDocument(
            document_id=doc_id,
            source_id=source_id,
            document_version=document_version.strip(),
            file_name=path.name,
            document_type=doc_type,
            checksum_sha256=checksum,
            page_count=len(pages),
            lifecycle_state=STATE_INGESTED,
            ingested_at=now_iso,
        )

    def list_documents(self, *, source_id: str | None = None) -> list[KnowledgeDocument]:
        q = "SELECT * FROM knowledge_documents"
        params: list[str] = []
        if source_id is not None:
            q += " WHERE source_id = ?"
            params.append(source_id)
        q += " ORDER BY ingested_at ASC"
        with closing(self._store.connect()) as conn:
            rows = conn.execute(q, tuple(params)).fetchall()
        return [
            KnowledgeDocument(
                document_id=str(r["document_id"]),
                source_id=str(r["source_id"]),
                document_version=str(r["document_version"]),
                file_name=str(r["file_name"]),
                document_type=str(r["document_type"]),
                checksum_sha256=str(r["checksum_sha256"]),
                page_count=int(r["page_count"]),
                lifecycle_state=str(r["lifecycle_state"]),
                ingested_at=str(r["ingested_at"]),
            )
            for r in rows
        ]
