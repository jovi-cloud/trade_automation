"""QORVEX M1.2: Knowledge Library reliability & quality correction tests."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import tempfile
import unittest
import zlib

from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.knowledge_library import (
    CAT_ACADEMIC_PAPER,
    CAT_NSE_DOC,
    CAT_RBI_PUB,
    EPISTEMIC_HYPOTHESIS,
    EPISTEMIC_INTERPRETATION,
    EPISTEMIC_SOURCE_FACT,
    SOURCE_ACTIVE,
    SOURCE_WITHDRAWN,
    STATE_EXTRACTED,
    STATE_SUPERSEDED,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
    ClaimExtractionService,
    DocumentIngestionService,
    KnowledgeGovernanceError,
    KnowledgeGovernanceService,
    KnowledgeIngestionError,
    KnowledgeLibraryError,
    KnowledgeLibraryStore,
    KnowledgeRetrievalService,
)


def _build_pdf_bytes(page_texts: list[str | None], *, compress: bool = False) -> bytes:
    """Build a valid multi-page PDF with optional FlateDecode streams for isolated tests."""
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages
    n = len(page_texts)
    kid_refs = " ".join(f"{3 + 2 * i} 0 R" for i in range(n)).encode("ascii")
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(b"2 0 obj\n<< /Type /Pages /Kids [ " + kid_refs + b" ] /Count " + str(n).encode("ascii") + b" >>\nendobj\n")

    font_obj_num = 3 + 2 * n
    for i, txt in enumerate(page_texts):
        page_num = 3 + 2 * i
        cont_num = page_num + 1
        objects.append(
            f"{page_num} 0 obj\n<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 {font_obj_num} 0 R >> >> /Contents {cont_num} 0 R >>\nendobj\n".encode("ascii")
        )
        if txt:
            safe = txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            raw_stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
        else:
            raw_stream = b"BT ET"
        if compress:
            payload = zlib.compress(raw_stream)
            hdr = f"<< /Length {len(payload)} /Filter /FlateDecode >>"
        else:
            payload = raw_stream
            hdr = f"<< /Length {len(payload)} >>"
        objects.append(
            f"{cont_num} 0 obj\n{hdr}\nstream\n".encode("ascii") + payload + b"\nendstream\nendobj\n"
        )

    objects.append(
        f"{font_obj_num} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n".encode("ascii")
    )

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


class M12ReliabilityTests(unittest.TestCase):
    def test_01_atomic_source_withdrawal_and_rollback_on_failure(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = KnowledgeLibraryStore(Path(tmp) / "kb.sqlite")
            ext = ClaimExtractionService(store)
            gov = KnowledgeGovernanceService(store)

            src = store.register_source(
                title="Synthetic Source",
                author_or_org="Org",
                publication_date="2026-01-01",
                document_type="TEXT",
                publisher="Pub",
                source_location="loc",
                source_category=CAT_NSE_DOC,
                licensing_status="SYNTHETIC",
                retrieval_date="2026-12-20",
            )
            c1 = ext.extract_claim(
                concept="C1",
                explanation="Claim 1",
                epistemic_category=EPISTEMIC_SOURCE_FACT,
                source_ids=[src.source_id],
                submitted_by="ANALYST_1",
            )
            c2 = ext.extract_claim(
                concept="C2",
                explanation="Claim 2",
                epistemic_category=EPISTEMIC_HYPOTHESIS,
                source_ids=[src.source_id],
                submitted_by="ANALYST_1",
            )

            # Inject failure via SQLite trigger on knowledge_reviews INSERT -> must rollback entire withdrawal!
            with store.connect() as conn, conn:
                conn.execute(
                    """
                    CREATE TRIGGER fail_review_insert
                    BEFORE INSERT ON knowledge_reviews
                    BEGIN
                        SELECT RAISE(ABORT, 'injected_review_failure');
                    END;
                    """
                )
            with self.assertRaises(sqlite3.DatabaseError):
                gov.withdraw_source(
                    src.source_id,
                    reviewer="OWNER_1",
                    reviewer_type="HUMAN_OWNER",
                    reason="test_rollback",
                )
            # Source MUST still be ACTIVE and both claims MUST still be EXTRACTED!
            self.assertEqual(store.get_source(src.source_id).status, SOURCE_ACTIVE)
            self.assertEqual(ext.get_claim(c1.claim_id).review_status, STATE_EXTRACTED)
            self.assertEqual(ext.get_claim(c2.claim_id).review_status, STATE_EXTRACTED)

            # Drop trigger -> withdrawal succeeds atomically for both claims
            with store.connect() as conn, conn:
                conn.execute("DROP TRIGGER fail_review_insert")
            cnt = gov.withdraw_source(
                src.source_id,
                reviewer="OWNER_1",
                reviewer_type="HUMAN_OWNER",
                reason="valid_withdrawal",
            )
            self.assertEqual(cnt, 2)
            self.assertEqual(store.get_source(src.source_id).status, SOURCE_WITHDRAWN)
            self.assertEqual(ext.get_claim(c1.claim_id).review_status, STATE_SUPERSEDED)
            self.assertEqual(ext.get_claim(c2.claim_id).review_status, STATE_SUPERSEDED)

    def test_02_submitted_by_and_actor_validation(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = KnowledgeLibraryStore(Path(tmp) / "kb.sqlite")
            ext = ClaimExtractionService(store)
            gov = KnowledgeGovernanceService(store)
            src = store.register_source(
                title="Synthetic Source",
                author_or_org="Org",
                publication_date="2026-01-01",
                document_type="TEXT",
                publisher="Pub",
                source_location="loc",
                source_category=CAT_NSE_DOC,
                licensing_status="SYNTHETIC",
                retrieval_date="2026-12-20",
            )

            for bad in (None, "", "   "):
                with self.assertRaises(KnowledgeGovernanceError):
                    ext.extract_claim(
                        concept="C",
                        explanation="E",
                        epistemic_category=EPISTEMIC_SOURCE_FACT,
                        source_ids=[src.source_id],
                        submitted_by=bad,
                    )

            c = ext.extract_claim(
                concept="C",
                explanation="E",
                epistemic_category=EPISTEMIC_INTERPRETATION,
                source_ids=[src.source_id],
                submitted_by="AI_ANALYST",
                is_ai_generated=True,
            )
            for bad_actor in ("", "   "):
                with self.assertRaises(KnowledgeGovernanceError):
                    gov.submit_for_review(c.claim_id, actor=bad_actor)

    def test_03_pypdf_multipage_flatedecode_empty_and_mixed_pages(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            store = KnowledgeLibraryStore(tmp_dir / "kb.sqlite")
            ing = DocumentIngestionService(store)
            ret = KnowledgeRetrievalService(store)
            src = store.register_source(
                title="MultiPage Compressed PDF",
                author_or_org="Org",
                publication_date="2026-02-01",
                document_type="PDF",
                publisher="Pub",
                source_location="loc",
                source_category=CAT_RBI_PUB,
                licensing_status="SYNTHETIC",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_VERIFIED,
            )

            # FlateDecode compressed 3-page PDF with empty page 2
            mixed_pdf = tmp_dir / "mixed_flate.pdf"
            mixed_pdf.write_bytes(
                _build_pdf_bytes(
                    [
                        "Page one liquidity baseline",
                        None,
                        "Page three repo rate transmission",
                    ],
                    compress=True,
                )
            )
            doc = ing.ingest_file(source_id=src.source_id, file_path=mixed_pdf, document_version="1.0")
            self.assertEqual(doc.page_count, 3)

            hits = ret.search("repo rate transmission")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0].page_ref, "3")

            # All-empty PDF fails closed
            empty_pdf = tmp_dir / "all_empty.pdf"
            empty_pdf.write_bytes(_build_pdf_bytes([None, None], compress=True))
            with self.assertRaises(KnowledgeIngestionError):
                ing.ingest_file(source_id=src.source_id, file_path=empty_pdf, document_version="2.0")

    def test_04_retrieval_filter_matrix_and_multisource_claims(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = KnowledgeLibraryStore(Path(tmp) / "kb.sqlite")
            ext = ClaimExtractionService(store)
            gov = KnowledgeGovernanceService(store)
            ret = KnowledgeRetrievalService(store)

            s_old = store.register_source(
                title="Old Paper",
                author_or_org="A1",
                publication_date="2024-01-10",
                document_type="TEXT",
                publisher="P1",
                source_location="l1",
                source_category=CAT_ACADEMIC_PAPER,
                licensing_status="SYNTHETIC",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_VERIFIED,
            )
            s_new = store.register_source(
                title="New RBI Note",
                author_or_org="RBI",
                publication_date="2026-05-20",
                document_type="TEXT",
                publisher="RBI",
                source_location="l2",
                source_category=CAT_RBI_PUB,
                licensing_status="SYNTHETIC",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_UNVERIFIED,
            )

            c_old = ext.extract_claim(
                concept="NIFTY Liquidity",
                explanation="Liquidity spread widens on expiry",
                epistemic_category=EPISTEMIC_SOURCE_FACT,
                source_ids=[s_old.source_id, s_new.source_id],
                page_ref="4",
                submitted_by="ANALYST_1",
            )
            c_new = ext.extract_claim(
                concept="NIFTY Liquidity",
                explanation="Liquidity spread compresses after open",
                epistemic_category=EPISTEMIC_HYPOTHESIS,
                source_ids=[s_new.source_id],
                page_ref="1",
                submitted_by="ANALYST_1",
            )
            ext.record_contradiction(
                claim_a_id=c_old.claim_id,
                claim_b_id=c_new.claim_id,
                description="Widens vs compresses",
            )

            # Date + category + epistemic filters
            r1 = ret.search(
                "NIFTY liquidity",
                min_publication_date="2025-01-01",
                source_category=CAT_RBI_PUB,
                epistemic_category=EPISTEMIC_HYPOTHESIS,
            )
            self.assertEqual([x.record_id for x in r1], [c_new.claim_id])
            self.assertEqual(len(r1[0].contradictions), 1)

            r2 = ret.search(
                "NIFTY liquidity",
                max_publication_date="2024-12-31",
                verification_status=VERIFICATION_VERIFIED,
            )
            self.assertEqual([x.record_id for x in r2], [c_old.claim_id])

            # Withdraw s_old -> excluded by default, visible with include_withdrawn=True
            gov.withdraw_source(
                s_old.source_id,
                reviewer="OWNER_1",
                reviewer_type="HUMAN_OWNER",
                reason="withdrawn_test",
            )
            self.assertEqual(
                [x for x in ret.search("NIFTY liquidity") if x.record_id == c_old.claim_id],
                [],
            )
            with_wd = ret.search("NIFTY liquidity", include_withdrawn=True)
            self.assertTrue(any(x.record_id == c_old.claim_id for x in with_wd))

    def test_05_wal_init_transient_retry_and_exhaustion(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "wal_test.sqlite"
            # Pre-create plain DB
            with sqlite3.connect(db_path) as c:
                c.execute("CREATE TABLE t (x INT)")

            # Exhausted retries raises KnowledgeLibraryError
            orig_connect = KnowledgeLibraryStore.connect

            class _LockedConn:
                def __init__(self, fail_n: int):
                    self.fail_n = fail_n
                    self.calls = 0

                def __call__(self, store_self):
                    self.calls += 1
                    real = orig_connect(store_self)
                    if self.calls <= self.fail_n:
                        class _Proxy:
                            def execute(self, sql, *a, **kw):
                                if "journal_mode" in sql:
                                    raise sqlite3.OperationalError("database is locked")
                                return real.execute(sql, *a, **kw)
                            def close(self):
                                real.close()
                            def __enter__(self):
                                return self
                            def __exit__(self, *args):
                                real.close()
                        return _Proxy()
                    return real

            # Exhaustion fails explicitly
            locker_fail = _LockedConn(5)
            KnowledgeLibraryStore.connect = lambda store_self: locker_fail(store_self)  # type: ignore[method-assign]
            try:
                with self.assertRaises(KnowledgeLibraryError):
                    KnowledgeLibraryStore(db_path, wal_max_retries=2, wal_retry_delay_seconds=0.0)
            finally:
                KnowledgeLibraryStore.connect = orig_connect  # type: ignore[method-assign]

            # Transient lock (1 failure, 3 retries) succeeds
            locker_ok = _LockedConn(1)
            KnowledgeLibraryStore.connect = lambda store_self: locker_ok(store_self)  # type: ignore[method-assign]
            try:
                s = KnowledgeLibraryStore(db_path, wal_max_retries=3, wal_retry_delay_seconds=0.0)
                self.assertTrue(s.db_path.exists())
            finally:
                KnowledgeLibraryStore.connect = orig_connect  # type: ignore[method-assign]

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
