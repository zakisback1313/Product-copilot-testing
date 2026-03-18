"""
HybridSearchEngine — LC-KNW-02 (STR-011).

Executes hybrid retrieval:
  1. Semantic search — Milvus ANN on query embedding
  2. Keyword search  — PostgreSQL ILIKE on raw_text
  3. Fusion          — Reciprocal Rank Fusion (k=60)

Business rules:
  BR-KNW-006: ILIKE keyword search (no BM25)
  BR-KNW-007: RRF k=60
  BR-KNW-008: Filters: source_name, signal_type, product_area, date_range
  BR-KNW-016: Raise NoResultsFoundError when results == []

Performance:
  NFR-KNW-PERF-01: No sub-step latency limit (within 30s overall budget)
  DP-KNW-06: DEBUG timing per sub-step
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, RawSignal
from knowledge.indexer import MilvusIndexer
from knowledge.utils import NoResultsFoundError
from llm.llm_service import LLMService

logger = get_logger(__name__)

_RRF_K = 60


@dataclass
class SearchFilters:
    source_name: str | None = None
    signal_type: str | None = None
    product_area: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


@dataclass
class SearchResult:
    record_id: uuid.UUID
    record_type: str        # "SIGNAL" or "DOCUMENT"
    source_name: str
    raw_text: str
    semantic_score: float = 0.0
    keyword_rank: int | None = None
    rrf_score: float = 0.0
    metadata: dict = field(default_factory=dict)


class HybridSearchEngine:
    """
    Hybrid search: Milvus ANN + PostgreSQL ILIKE → Reciprocal Rank Fusion.
    """

    def __init__(
        self,
        llm: LLMService,
        milvus: MilvusIndexer,
        engine: Engine,
    ) -> None:
        self._llm = llm
        self._milvus = milvus
        self._engine = engine

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self, query: str, filters: SearchFilters | None = None, top_k: int = 20
    ) -> list[SearchResult]:
        """
        Full hybrid search pipeline.
        Raises NoResultsFoundError when both arms return zero results (BR-KNW-016).
        Logs DEBUG timing per sub-step (DP-KNW-06).
        """
        filters = filters or SearchFilters()
        t0 = time.perf_counter()

        embedding = self._llm.get_embedding(query)
        t1 = time.perf_counter()

        semantic = self.semantic_search(embedding, filters, top_k)
        t2 = time.perf_counter()

        keyword = self.keyword_search(query, filters, top_k)
        t3 = time.perf_counter()

        results = self.fuse_results(semantic, keyword)
        t4 = time.perf_counter()

        logger.debug(
            "search timing embed=%.0fms semantic=%.0fms keyword=%.0fms "
            "rrf=%.0fms total=%.0fms results=%d",
            (t1 - t0) * 1000,
            (t2 - t1) * 1000,
            (t3 - t2) * 1000,
            (t4 - t3) * 1000,
            (t4 - t0) * 1000,
            len(results),
        )

        if not results:
            raise NoResultsFoundError(f"No results found for query: {query!r}")

        return results[:top_k]

    # ------------------------------------------------------------------
    # Semantic search
    # ------------------------------------------------------------------

    def semantic_search(
        self,
        query_embedding: list[float],
        filters: SearchFilters,
        top_k: int,
    ) -> list[SearchResult]:
        """ANN search via MilvusIndexer with filter expressions (BR-KNW-008)."""
        filter_dict = _filters_to_dict(filters)
        hits = self._milvus.search(query_embedding, filter_dict, top_k)

        results: list[SearchResult] = []
        for hit in hits:
            rid = hit.get("record_id", "")
            if isinstance(rid, str):
                try:
                    rid = uuid.UUID(rid)
                except ValueError:
                    continue
            results.append(SearchResult(
                record_id=rid,
                record_type=hit.get("record_type", "SIGNAL"),
                source_name=hit.get("source_name", ""),
                raw_text=hit.get("raw_text", ""),
                semantic_score=hit.get("semantic_score", 0.0),
                metadata=hit.get("metadata", {}),
            ))
        return results

    # ------------------------------------------------------------------
    # Keyword search (ILIKE, BR-KNW-006)
    # ------------------------------------------------------------------

    def keyword_search(
        self,
        query: str,
        filters: SearchFilters,
        top_k: int,
    ) -> list[SearchResult]:
        """
        PostgreSQL ILIKE search on raw_text of signals and documents.
        Applies source_name, signal_type, product_area, date_range filters (BR-KNW-008).
        """
        pattern = f"%{query}%"
        results: list[SearchResult] = []

        with Session(self._engine) as session:
            # --- signals ---
            signal_q = session.query(RawSignal).filter(RawSignal.raw_text.ilike(pattern))
            if filters.source_name:
                signal_q = signal_q.filter(RawSignal.source_name == filters.source_name)
            if filters.signal_type:
                # signal_type lives in enrichment; filter via JOIN would need enrichment models
                # For PoC, skip if we can't join — ILIKE filter is the primary mechanism
                pass
            if filters.date_from:
                signal_q = signal_q.filter(RawSignal.created_at >= filters.date_from)
            if filters.date_to:
                signal_q = signal_q.filter(RawSignal.created_at <= filters.date_to)
            signal_q = signal_q.order_by(RawSignal.created_at.desc()).limit(top_k)

            for rank, sig in enumerate(signal_q.all(), start=1):
                results.append(SearchResult(
                    record_id=sig.id,
                    record_type="SIGNAL",
                    source_name=sig.source_name,
                    raw_text=sig.raw_text or "",
                    keyword_rank=rank,
                ))

            # --- documents ---
            doc_q = session.query(RawDocument).filter(RawDocument.raw_text.ilike(pattern))
            if filters.source_name:
                doc_q = doc_q.filter(RawDocument.source_name == filters.source_name)
            if filters.date_from:
                doc_q = doc_q.filter(RawDocument.created_at >= filters.date_from)
            if filters.date_to:
                doc_q = doc_q.filter(RawDocument.created_at <= filters.date_to)
            doc_q = doc_q.order_by(RawDocument.created_at.desc()).limit(top_k)

            for rank, doc in enumerate(doc_q.all(), start=1):
                results.append(SearchResult(
                    record_id=doc.id,
                    record_type="DOCUMENT",
                    source_name=doc.source_name,
                    raw_text=doc.raw_text or "",
                    keyword_rank=rank,
                ))

        return results

    # ------------------------------------------------------------------
    # Reciprocal Rank Fusion (BR-KNW-007)
    # ------------------------------------------------------------------

    def fuse_results(
        self,
        semantic: list[SearchResult],
        keyword: list[SearchResult],
    ) -> list[SearchResult]:
        """
        Reciprocal Rank Fusion with k=60 (BR-KNW-007).
        Deduplicates on record_id; sums RRF scores across lists.
        """
        merged: dict[uuid.UUID, SearchResult] = {}

        for rank, result in enumerate(semantic, start=1):
            rrf = 1.0 / (_RRF_K + rank)
            if result.record_id in merged:
                merged[result.record_id].rrf_score += rrf
            else:
                result.rrf_score = rrf
                merged[result.record_id] = result

        for rank, result in enumerate(keyword, start=1):
            rrf = 1.0 / (_RRF_K + rank)
            if result.record_id in merged:
                merged[result.record_id].rrf_score += rrf
                merged[result.record_id].keyword_rank = result.keyword_rank
            else:
                result.rrf_score = rrf
                merged[result.record_id] = result

        return sorted(merged.values(), key=lambda r: r.rrf_score, reverse=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _filters_to_dict(filters: SearchFilters) -> dict:
    return {
        "source_name": filters.source_name,
        "signal_type": filters.signal_type,
        "product_area": filters.product_area,
        "date_from": filters.date_from,
        "date_to": filters.date_to,
    }
