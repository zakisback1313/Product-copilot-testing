"""
KnowledgeIndexingService — LC-KNW-05 (STR-011).

Top-level orchestrator for the Knowledge Layer.

Responsibilities:
  - Establish Milvus connection at startup (DP-KNW-01)
  - Instantiate all knowledge components
  - Run per-source indexing loops for signals and documents
  - Per-record exception isolation (DP-KNW-04)
  - Fire AlertWebhookService on any indexing failures (NFR-KNW-ALERT-01)

Design patterns:
  DP-KNW-01: connections.connect() called once at __init__
  DP-KNW-02: one DB session per record
  DP-KNW-03: Milvus retry in MilvusIndexer._upsert_with_retry()
  DP-KNW-04: per-record try/except, loop never halts
  DP-KNW-05: FreshnessTracker.record_refresh() is UNIT-01's responsibility
  NFR-KNW-PERF-03: sequential processing (one record at a time)
  NFR-KNW-OBS-01: run-level INFO logs only
  BR-KNW-001: skip INDEXED records
  BR-KNW-002: paragraph chunking on '\n\n'
  BR-KNW-003: all enrichment metadata stored as Milvus fields
"""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from pymilvus import connections
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from db.base import get_engine
from ingestion.alert import AlertWebhookService
from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, RawSignal
from knowledge.indexer import MilvusIndexer
from knowledge.models import IndexingStatus, IndexingStatusEnum, RecordType
from knowledge.utils import sanitize_error
from llm.llm_service import LLMService

# Enrichment model imports (read-only; UNIT-02 owns these tables)
from enrichment.models import (
    EnrichmentOverallStatus,
    SignalClassification,
    SignalPersonaExtraction,
    SignalProductMapping,
    SignalSentiment,
    SignalThemeAssignment,
)

logger = get_logger(__name__)


@dataclass
class IndexingResult:
    attempted: int = 0
    indexed: int = 0
    skipped: int = 0
    failed: int = 0

    def __str__(self) -> str:
        return (
            f"attempted={self.attempted} indexed={self.indexed} "
            f"skipped={self.skipped} failed={self.failed}"
        )


class KnowledgeIndexingService:
    """
    Orchestrates signal and document indexing into Milvus.
    Establishes Milvus connection once at startup (DP-KNW-01).
    """

    def __init__(self, engine: Engine | None = None) -> None:
        self._engine = engine or get_engine()
        # Establish Milvus connection (DP-KNW-01)
        connections.connect(
            alias="default",
            host=os.environ.get("MILVUS_HOST", "localhost"),
            port=int(os.environ.get("MILVUS_PORT", 19530)),
        )
        self._milvus = MilvusIndexer()
        self._llm = LLMService()
        self._alert = AlertWebhookService()

    # ------------------------------------------------------------------
    # Signal indexing
    # ------------------------------------------------------------------

    def index_for_source(self, source_name: str) -> IndexingResult:
        """
        Index all unindexed enriched signals for the given source.
        Per-record session (DP-KNW-02). Run-level INFO logs (NFR-KNW-OBS-01).
        """
        logger.info("Indexing started for source=%s (signals)", source_name)
        result = IndexingResult()

        with Session(self._engine) as session:
            signals = (
                session.query(RawSignal)
                .filter(
                    RawSignal.source_name == source_name,
                    RawSignal.is_enriched.is_(True),
                )
                .all()
            )

        for signal in signals:
            result.attempted += 1
            try:
                outcome = self._index_single_signal(signal)
                if outcome == "indexed":
                    result.indexed += 1
                elif outcome == "skipped":
                    result.skipped += 1
                else:
                    result.failed += 1
            except Exception as exc:
                result.failed += 1
                logger.error(
                    "Unexpected error indexing signal %s: %s", signal.id, sanitize_error(exc)
                )

        logger.info("Indexing complete source=%s (signals): %s", source_name, result)

        if result.failed > 0:
            self._alert.notify_stale(
                source_name=source_name, run_id=str(uuid.uuid4())
            )

        return result

    def _index_single_signal(self, signal: RawSignal) -> str:
        """
        Index one signal. Returns 'indexed', 'skipped', or 'failed'.
        Per-record DB session (DP-KNW-02). BR-KNW-001: skip if INDEXED.
        """
        with Session(self._engine) as session:
            # Skip-if-indexed (BR-KNW-001)
            existing = (
                session.query(IndexingStatus)
                .filter_by(record_id=signal.id, record_type=RecordType.SIGNAL)
                .first()
            )
            if existing and existing.status == IndexingStatusEnum.INDEXED:
                return "skipped"

            try:
                embedding = self._llm.get_embedding(signal.raw_text or "")
                record = _build_signal_milvus_record(signal, embedding, session)
                milvus_pk = self._milvus.index_signal(record)

                status = IndexingStatus(
                    id=uuid.uuid4(),
                    record_id=signal.id,
                    record_type=RecordType.SIGNAL,
                    status=IndexingStatusEnum.INDEXED,
                    milvus_pk=milvus_pk,
                    indexed_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    attempt_count=1,
                )
                session.merge(status)
                session.commit()
                return "indexed"

            except Exception as exc:
                err = sanitize_error(exc)
                logger.error("Failed to index signal %s: %s", signal.id, err)
                status = IndexingStatus(
                    id=uuid.uuid4(),
                    record_id=signal.id,
                    record_type=RecordType.SIGNAL,
                    status=IndexingStatusEnum.FAILED,
                    error_message=err,
                    attempt_count=1,
                )
                session.merge(status)
                session.commit()
                return "failed"

    # ------------------------------------------------------------------
    # Document indexing
    # ------------------------------------------------------------------

    def index_documents_for_source(self, source_name: str) -> IndexingResult:
        """
        Index all unindexed documents for the given source.
        Paragraph-level chunking on '\n\n' (BR-KNW-002).
        """
        logger.info("Indexing started for source=%s (documents)", source_name)
        result = IndexingResult()

        with Session(self._engine) as session:
            documents = (
                session.query(RawDocument)
                .filter(RawDocument.source_name == source_name)
                .all()
            )

        for doc in documents:
            result.attempted += 1
            try:
                outcome = self._index_single_document(doc)
                if outcome == "indexed":
                    result.indexed += 1
                elif outcome == "skipped":
                    result.skipped += 1
                else:
                    result.failed += 1
            except Exception as exc:
                result.failed += 1
                logger.error(
                    "Unexpected error indexing document %s: %s", doc.id, sanitize_error(exc)
                )

        logger.info("Indexing complete source=%s (documents): %s", source_name, result)

        if result.failed > 0:
            self._alert.notify_stale(
                source_name=source_name, run_id=str(uuid.uuid4())
            )

        return result

    def _index_single_document(self, doc: RawDocument) -> str:
        """Index one document (all chunks). Returns 'indexed', 'skipped', or 'failed'."""
        with Session(self._engine) as session:
            existing = (
                session.query(IndexingStatus)
                .filter_by(record_id=doc.id, record_type=RecordType.DOCUMENT)
                .first()
            )
            if existing and existing.status == IndexingStatusEnum.INDEXED:
                return "skipped"

        # Chunk on paragraph separator (BR-KNW-002)
        raw_text = doc.raw_text or ""
        chunks = [c for c in raw_text.split("\n\n") if c.strip()]
        if not chunks:
            chunks = [raw_text]

        first_pk: int | None = None
        try:
            for chunk_index, chunk_text in enumerate(chunks):
                embedding = self._llm.get_embedding(chunk_text)
                record = {
                    "document_id": str(doc.id),
                    "chunk_index": chunk_index,
                    "embedding": embedding,
                    "source_name": doc.source_name or "",
                    "chunk_text": chunk_text[:2048],
                    "indexed_at": int(
                        datetime.now(timezone.utc).timestamp() * 1000
                    ),
                }
                pk = self._milvus.index_document_chunk(record)
                if first_pk is None:
                    first_pk = pk

            with Session(self._engine) as session:
                status = IndexingStatus(
                    id=uuid.uuid4(),
                    record_id=doc.id,
                    record_type=RecordType.DOCUMENT,
                    status=IndexingStatusEnum.INDEXED,
                    milvus_pk=first_pk,
                    indexed_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    attempt_count=1,
                )
                session.merge(status)
                session.commit()
            return "indexed"

        except Exception as exc:
            err = sanitize_error(exc)
            logger.error("Failed to index document %s: %s", doc.id, err)
            with Session(self._engine) as session:
                status = IndexingStatus(
                    id=uuid.uuid4(),
                    record_id=doc.id,
                    record_type=RecordType.DOCUMENT,
                    status=IndexingStatusEnum.FAILED,
                    error_message=err,
                    attempt_count=1,
                )
                session.merge(status)
                session.commit()
            return "failed"


# ---------------------------------------------------------------------------
# Helper: build Milvus record dict for a signal (BR-KNW-003)
# ---------------------------------------------------------------------------

def _build_signal_milvus_record(
    signal: RawSignal,
    embedding: list[float],
    session: Session,
) -> dict:
    """
    Build the Milvus record dict including all enrichment metadata (BR-KNW-003).
    Defaults applied for missing enrichment data.
    """
    classification = session.get(SignalClassification, signal.id)
    product_mapping = session.get(SignalProductMapping, signal.id)
    theme_assignment = (
        session.query(SignalThemeAssignment)
        .filter_by(signal_id=signal.id)
        .first()
    )
    persona = session.get(SignalPersonaExtraction, signal.id)
    sentiment = session.get(SignalSentiment, signal.id)

    return {
        "signal_id": str(signal.id),
        "embedding": embedding,
        "source_name": signal.source_name or "",
        "signal_type": (classification.signal_type.value if classification else "OTHER"),
        "product_area": (product_mapping.product_area if product_mapping else "UNKNOWN"),
        "theme_cluster_id": (
            str(theme_assignment.cluster_id) if theme_assignment else ""
        ),
        "sentiment_label": (
            sentiment.sentiment_label.value if sentiment else "NEUTRAL"
        ),
        "sentiment_score": (float(sentiment.sentiment_score) if sentiment else 0.0),
        "personas": json.dumps(persona.personas if persona else []),
        "topics": json.dumps(persona.topics if persona else []),
        "indexed_at": int(datetime.now(timezone.utc).timestamp() * 1000),
    }
