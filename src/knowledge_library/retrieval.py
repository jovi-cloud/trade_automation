"""Transparent keyword & phrase retrieval with full source provenance and filters."""

from __future__ import annotations

from contextlib import closing
import json
import re

from src.knowledge_library.models import (
    EPISTEMIC_SOURCE_FACT,
    SOURCE_SUPERSEDED,
    SOURCE_WITHDRAWN,
    RetrievalResult,
)
from src.knowledge_library.store import KnowledgeLibraryStore

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _score_text(query_tokens: list[str], phrase: str, text: str) -> float:
    if not query_tokens:
        return 0.0
    text_lower = text.lower()
    text_tokens = set(_tokenize(text_lower))
    if not text_tokens:
        return 0.0
    matched = sum(1 for t in query_tokens if t in text_tokens)
    if matched == 0:
        return 0.0
    base = matched / len(query_tokens)
    phrase_bonus = 0.25 if phrase and phrase in text_lower else 0.0
    return round(min(1.0, base * 0.75 + phrase_bonus), 4)


class KnowledgeRetrievalService:
    """Keyword-based traceable retrieval across chunks and claims."""

    def __init__(self, store: KnowledgeLibraryStore) -> None:
        self._store = store

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        source_category: str | None = None,
        min_publication_date: str | None = None,
        max_publication_date: str | None = None,
        verification_status: str | None = None,
        epistemic_category: str | None = None,
        include_withdrawn: bool = False,
        include_superseded: bool = False,
    ) -> list[RetrievalResult]:
        q_phrase = " ".join(_tokenize(query))
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []

        results: list[RetrievalResult] = []
        with closing(self._store.connect()) as conn:
            sources = {s.source_id: s for s in self._store.list_sources()}
            contradictions_map: dict[str, list[str]] = {}
            for cr in conn.execute("SELECT * FROM knowledge_contradictions").fetchall():
                a, b, desc = str(cr["claim_a_id"]), str(cr["claim_b_id"]), str(cr["description"])
                contradictions_map.setdefault(a, []).append(f"contradicts:{b}:{desc}")
                contradictions_map.setdefault(b, []).append(f"contradicts:{a}:{desc}")

            # 1. Search source passages (chunks)
            if epistemic_category is None or epistemic_category == EPISTEMIC_SOURCE_FACT:
                chunk_rows = conn.execute("SELECT * FROM knowledge_chunks").fetchall()
                for r in chunk_rows:
                    src = sources.get(str(r["source_id"]))
                    if src is None:
                        continue
                    if not include_withdrawn and src.status == SOURCE_WITHDRAWN:
                        continue
                    if not include_superseded and src.status == SOURCE_SUPERSEDED:
                        continue
                    if source_category is not None and src.source_category != source_category:
                        continue
                    if verification_status is not None and src.verification_status != verification_status:
                        continue
                    if min_publication_date is not None and src.publication_date < min_publication_date:
                        continue
                    if max_publication_date is not None and src.publication_date > max_publication_date:
                        continue

                    text = str(r["text"])
                    sc = _score_text(q_tokens, q_phrase, text)
                    if sc <= 0.0:
                        continue
                    results.append(
                        RetrievalResult(
                            result_type="CHUNK",
                            record_id=str(r["chunk_id"]),
                            source_id=src.source_id,
                            source_title=src.title,
                            author_or_org=src.author_or_org,
                            publication_date=src.publication_date,
                            document_version=str(r["document_version"]),
                            verification_status=src.verification_status,
                            epistemic_category=EPISTEMIC_SOURCE_FACT,
                            page_ref=str(r["page_number"]) if r["page_number"] is not None else None,
                            section_ref=r["section_ref"],
                            excerpt=text[:300],
                            relevance_score=sc,
                            is_ai_generated=False,
                        )
                    )

            # 2. Search extracted claims
            claim_rows = conn.execute("SELECT * FROM knowledge_claims").fetchall()
            for r in claim_rows:
                ep = str(r["epistemic_category"])
                if epistemic_category is not None and ep != epistemic_category:
                    continue
                src_ids = json.loads(r["source_ids_json"])
                primary_src = sources.get(str(src_ids[0])) if src_ids else None
                if primary_src is None:
                    continue
                if not include_withdrawn and primary_src.status == SOURCE_WITHDRAWN:
                    continue
                if not include_superseded and primary_src.status == SOURCE_SUPERSEDED:
                    continue
                if source_category is not None and primary_src.source_category != source_category:
                    continue
                if verification_status is not None and primary_src.verification_status != verification_status:
                    continue
                if min_publication_date is not None and primary_src.publication_date < min_publication_date:
                    continue
                if max_publication_date is not None and primary_src.publication_date > max_publication_date:
                    continue

                combined = f"{r['concept']} {r['explanation']}"
                sc = _score_text(q_tokens, q_phrase, combined)
                if sc <= 0.0:
                    continue
                cid = str(r["claim_id"])
                results.append(
                    RetrievalResult(
                        result_type="CLAIM",
                        record_id=cid,
                        source_id=primary_src.source_id,
                        source_title=primary_src.title,
                        author_or_org=primary_src.author_or_org,
                        publication_date=primary_src.publication_date,
                        document_version=str(r["version"]),
                        verification_status=primary_src.verification_status,
                        epistemic_category=ep,
                        page_ref=r["page_ref"],
                        section_ref=r["section_ref"],
                        excerpt=f"{r['concept']}: {r['explanation']}"[:300],
                        relevance_score=sc,
                        is_ai_generated=bool(int(r["is_ai_generated"])),
                        contradictions=tuple(contradictions_map.get(cid, ())),
                    )
                )

        results.sort(key=lambda x: (-x.relevance_score, x.result_type, x.record_id))
        return results[: max(1, int(limit))]
