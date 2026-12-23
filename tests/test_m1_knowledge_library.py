"""QORVEX M1: Institutional Research & Knowledge Library tests (synthetic fixtures)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.knowledge_library import (
    CAT_ACADEMIC_PAPER,
    CAT_NSE_DOC,
    CAT_RBI_PUB,
    CAT_SEBI_PUB,
    CAT_TEXTBOOK,
    EPISTEMIC_EMPIRICAL_FINDING,
    EPISTEMIC_HYPOTHESIS,
    EPISTEMIC_INTERPRETATION,
    EPISTEMIC_SOURCE_FACT,
    EPISTEMIC_VALIDATED_KNOWLEDGE,
    SOURCE_WITHDRAWN,
    STATE_APPROVED,
    STATE_EXTRACTED,
    STATE_PENDING_REVIEW,
    STATE_REJECTED,
    STATE_SUPERSEDED,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
    ClaimExtractionService,
    DocumentIngestionService,
    DuplicateDocumentError,
    KnowledgeGovernanceError,
    KnowledgeGovernanceService,
    KnowledgeIngestionError,
    KnowledgeLibraryError,
    KnowledgeLibraryStore,
    KnowledgeRetrievalService,
)


def _minimal_pdf_bytes(text: str) -> bytes:
    """Create a minimal valid single-page PDF with xref/startxref for isolated tests."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [ 3 0 R ] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offs = [0]
    for obj in objs:
        offs.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offs)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offs[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {len(offs)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


class M1KnowledgeLibraryTests(unittest.TestCase):
    def test_01_source_registry_validation_and_multi_category(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = KnowledgeLibraryStore(Path(tmp) / "kb.sqlite")
            s1 = store.register_source(
                title="Synthetic NIFTY 50 Index Methodology",
                author_or_org="NSE Indices (Synthetic Test Fixture)",
                publication_date="2026-01-15",
                document_type="PDF",
                publisher="NSE",
                source_location="synthetic://nifty50_methodology.pdf",
                source_category=CAT_NSE_DOC,
                licensing_status="SYNTHETIC_TEST_FIXTURE",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_VERIFIED,
            )
            s2 = store.register_source(
                title="Synthetic RBI Monetary Policy Note",
                author_or_org="RBI (Synthetic Test Fixture)",
                publication_date="2026-06-01",
                document_type="TEXT",
                publisher="RBI",
                source_location="synthetic://rbi_policy.txt",
                source_category=CAT_RBI_PUB,
                licensing_status="SYNTHETIC_TEST_FIXTURE",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_UNVERIFIED,
            )
            self.assertEqual(len(store.list_sources()), 2)
            self.assertEqual(len(store.list_sources(source_category=CAT_NSE_DOC)), 1)
            self.assertEqual(store.get_source(s1.source_id).title, s1.title)
            self.assertEqual(store.get_source(s2.source_id).verification_status, VERIFICATION_UNVERIFIED)

            with self.assertRaises(KnowledgeLibraryError):
                store.register_source(
                    title="Bad Cat",
                    author_or_org="Org",
                    publication_date="2026-01-01",
                    document_type="TEXT",
                    publisher="Pub",
                    source_location="loc",
                    source_category="INVALID_CAT",
                    licensing_status="TEST",
                    retrieval_date="2026-12-20",
                )

    def test_02_ingestion_pdf_text_duplicates_versioning_and_unreadable(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            store = KnowledgeLibraryStore(tmp_dir / "kb.sqlite")
            ing = DocumentIngestionService(store)

            src = store.register_source(
                title="Synthetic Microstructure Excerpt",
                author_or_org="Author (Synthetic)",
                publication_date="2025-10-01",
                document_type="PDF",
                publisher="Press",
                source_location="synthetic://microstructure.pdf",
                source_category=CAT_TEXTBOOK,
                licensing_status="SYNTHETIC_TEST_FIXTURE",
                retrieval_date="2026-12-20",
            )

            # Valid PDF ingestion
            pdf_path = tmp_dir / "sample.pdf"
            pdf_path.write_bytes(_minimal_pdf_bytes("Order book imbalance affects short-horizon NIFTY returns"))
            doc1 = ing.ingest_file(source_id=src.source_id, file_path=pdf_path, document_version="1.0")
            self.assertEqual(doc1.page_count, 1)

            # Duplicate checksum rejected
            with self.assertRaises(DuplicateDocumentError):
                ing.ingest_file(source_id=src.source_id, file_path=pdf_path, document_version="1.1")

            # Revised text document creates v2.0 while preserving v1.0
            txt_v2 = tmp_dir / "sample_v2.md"
            txt_v2.write_text("# Section 1\nPage one content.\f# Section 2\nPage two volatility clustering.", encoding="utf-8")
            doc2 = ing.ingest_file(source_id=src.source_id, file_path=txt_v2, document_version="2.0")
            self.assertEqual(doc2.page_count, 2)
            self.assertEqual(len(ing.list_documents(source_id=src.source_id)), 2)

            # Encrypted PDF fails closed and logs failure
            enc_pdf = tmp_dir / "encrypted.pdf"
            enc_pdf.write_bytes(b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj\n")
            with self.assertRaises(KnowledgeIngestionError):
                ing.ingest_file(source_id=src.source_id, file_path=enc_pdf)

            # Malformed PDF fails closed
            bad_pdf = tmp_dir / "malformed.pdf"
            bad_pdf.write_bytes(b"NOT_A_PDF_FILE")
            with self.assertRaises(KnowledgeIngestionError):
                ing.ingest_file(source_id=src.source_id, file_path=bad_pdf)

            self.assertGreaterEqual(len(store.list_ingestion_failures()), 2)

    def test_03_extraction_retrieval_contradictions_and_governance_restart(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "kb.sqlite"
            store = KnowledgeLibraryStore(db_path)
            ing = DocumentIngestionService(store)
            ext = ClaimExtractionService(store)
            ret = KnowledgeRetrievalService(store)
            gov = KnowledgeGovernanceService(store)

            s_nse = store.register_source(
                title="Synthetic NSE Volatility Study",
                author_or_org="NSE Research (Synthetic)",
                publication_date="2026-03-01",
                document_type="TEXT",
                publisher="NSE",
                source_location="synthetic://nse_vol.txt",
                source_category=CAT_ACADEMIC_PAPER,
                licensing_status="SYNTHETIC_TEST_FIXTURE",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_VERIFIED,
            )
            s_sebi = store.register_source(
                title="Synthetic SEBI Circular",
                author_or_org="SEBI (Synthetic)",
                publication_date="2025-02-04",
                document_type="TEXT",
                publisher="SEBI",
                source_location="synthetic://sebi_algo.txt",
                source_category=CAT_SEBI_PUB,
                licensing_status="SYNTHETIC_TEST_FIXTURE",
                retrieval_date="2026-12-20",
                verification_status=VERIFICATION_VERIFIED,
            )
            f1 = tmp_dir / "nse.txt"
            f1.write_text("Volatility clustering is persistent in NIFTY 5m returns.", encoding="utf-8")
            doc = ing.ingest_file(source_id=s_nse.source_id, file_path=f1)

            # Cannot auto-promote directly to VALIDATED_KNOWLEDGE
            with self.assertRaises(KnowledgeGovernanceError):
                ext.extract_claim(
                    concept="Volatility Clustering",
                    explanation="Direct validated claim",
                    epistemic_category=EPISTEMIC_VALIDATED_KNOWLEDGE,
                    source_ids=[s_nse.source_id],
                )

            c_fact = ext.extract_claim(
                concept="NIFTY Volatility Clustering",
                explanation="High-volatility 5m regimes cluster intraday.",
                epistemic_category=EPISTEMIC_SOURCE_FACT,
                source_ids=[s_nse.source_id],
                page_ref="1",
                document_id=doc.document_id,
                submitted_by="ANALYST_1",
            )
            c_hyp = ext.extract_claim(
                concept="NIFTY Mean Reversion",
                explanation="Volatility spikes immediately mean-revert within one bar.",
                epistemic_category=EPISTEMIC_HYPOTHESIS,
                source_ids=[s_sebi.source_id],
                page_ref="2",
                submitted_by="ANALYST_1",
                is_ai_generated=True,
            )
            ext.record_contradiction(
                claim_a_id=c_fact.claim_id,
                claim_b_id=c_hyp.claim_id,
                description="Clustering persistence vs immediate reversion",
            )

            # Retrieval returns traceable passages with filters & contradictions
            hits = ret.search("volatility clustering", verification_status=VERIFICATION_VERIFIED)
            self.assertGreaterEqual(len(hits), 2)
            claim_hits = [h for h in hits if h.result_type == "CLAIM" and h.record_id == c_fact.claim_id]
            self.assertEqual(len(claim_hits), 1)
            self.assertFalse(claim_hits[0].is_ai_generated)
            self.assertEqual(len(claim_hits[0].contradictions), 1)

            # Governance workflow: submit -> anti-self-approval -> unauthorised actor -> human owner approval
            gov.submit_for_review(c_fact.claim_id, actor="ANALYST_1")
            with self.assertRaises(KnowledgeGovernanceError):
                gov.approve_claim(c_fact.claim_id, reviewer="ANALYST_1", reviewer_type="HUMAN_OWNER")
            with self.assertRaises(KnowledgeGovernanceError):
                gov.approve_claim(c_fact.claim_id, reviewer="AI_BOT", reviewer_type="SYSTEM")

            approved = gov.approve_claim(
                c_fact.claim_id,
                reviewer="OWNER_1",
                reviewer_type="HUMAN_OWNER",
                promote_to_validated=True,
            )
            self.assertEqual(approved.review_status, STATE_APPROVED)
            self.assertEqual(approved.epistemic_category, EPISTEMIC_VALIDATED_KNOWLEDGE)

            # Rejection requires reason
            gov.submit_for_review(c_hyp.claim_id, actor="ANALYST_1")
            rej = gov.reject_claim(
                c_hyp.claim_id,
                reviewer="OWNER_1",
                reviewer_type="HUMAN_OWNER",
                reason="Contradicted by empirical clustering",
            )
            self.assertEqual(rej.review_status, STATE_REJECTED)

            # Persistence across restart
            reopened_store = KnowledgeLibraryStore(db_path)
            reopened_ext = ClaimExtractionService(reopened_store)
            self.assertEqual(reopened_ext.get_claim(c_fact.claim_id).epistemic_category, EPISTEMIC_VALIDATED_KNOWLEDGE)

            # Source withdrawal supersedes dependent claims and hides from default retrieval
            reopened_gov = KnowledgeGovernanceService(reopened_store)
            sup_cnt = reopened_gov.withdraw_source(
                s_nse.source_id, reviewer="OWNER_1", reviewer_type="HUMAN_OWNER", reason="superseded_edition"
            )
            self.assertEqual(sup_cnt, 1)
            self.assertEqual(reopened_store.get_source(s_nse.source_id).status, SOURCE_WITHDRAWN)
            self.assertEqual(reopened_ext.get_claim(c_fact.claim_id).review_status, STATE_SUPERSEDED)
            reopened_ret = KnowledgeRetrievalService(reopened_store)
            self.assertEqual(
                [h for h in reopened_ret.search("volatility clustering") if h.source_id == s_nse.source_id],
                [],
            )

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
