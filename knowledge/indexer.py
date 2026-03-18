"""
MilvusIndexer — LC-KNW-01.

Manages all Milvus collection operations:
  - Schema creation (signals_index, documents_index) at startup
  - Vector upsert with 3-retry exponential backoff (DP-KNW-03)
  - ANN search with metadata filter expressions
  - Collection stats

Design patterns:
  - DP-KNW-01: uses the "default" connection alias established by KnowledgeIndexingService
  - DP-KNW-03: _upsert_with_retry() wraps insert + flush with tenacity @retry
  - BR-KNW-004: Milvus AUTOINDEX (no explicit index type)
  - NFR-KNW-REL-01: 3 attempts, exponential backoff 2s/4s/8s
"""

import time
from typing import Any

from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    utility,
)
from pymilvus.exceptions import MilvusException
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ingestion.logging_config import get_logger

logger = get_logger(__name__)

_EMBEDDING_DIM = 1536

# ---------------------------------------------------------------------------
# Collection schemas
# ---------------------------------------------------------------------------

_SIGNALS_FIELDS = [
    FieldSchema("pk", DataType.INT64, is_primary=True, auto_id=True),
    FieldSchema("signal_id", DataType.VARCHAR, max_length=36),
    FieldSchema("embedding", DataType.FLOAT_VECTOR, dim=_EMBEDDING_DIM),
    FieldSchema("source_name", DataType.VARCHAR, max_length=64),
    FieldSchema("signal_type", DataType.VARCHAR, max_length=16),
    FieldSchema("product_area", DataType.VARCHAR, max_length=128),
    FieldSchema("theme_cluster_id", DataType.VARCHAR, max_length=36),
    FieldSchema("sentiment_label", DataType.VARCHAR, max_length=16),
    FieldSchema("sentiment_score", DataType.FLOAT),
    FieldSchema("personas", DataType.VARCHAR, max_length=512),
    FieldSchema("topics", DataType.VARCHAR, max_length=512),
    FieldSchema("indexed_at", DataType.INT64),
]

_DOCUMENTS_FIELDS = [
    FieldSchema("pk", DataType.INT64, is_primary=True, auto_id=True),
    FieldSchema("document_id", DataType.VARCHAR, max_length=36),
    FieldSchema("chunk_index", DataType.INT32),
    FieldSchema("embedding", DataType.FLOAT_VECTOR, dim=_EMBEDDING_DIM),
    FieldSchema("source_name", DataType.VARCHAR, max_length=64),
    FieldSchema("chunk_text", DataType.VARCHAR, max_length=2048),
    FieldSchema("indexed_at", DataType.INT64),
]


class MilvusIndexer:
    """
    Wrapper around pymilvus Collection API.
    Expects connections.connect() to have been called (by KnowledgeIndexingService).
    """

    def __init__(self) -> None:
        self._ensure_collection("signals_index", _SIGNALS_FIELDS)
        self._ensure_collection("documents_index", _DOCUMENTS_FIELDS)

    # ------------------------------------------------------------------
    # Collection management
    # ------------------------------------------------------------------

    def _ensure_collection(self, name: str, fields: list[FieldSchema]) -> None:
        """Create collection + AUTOINDEX if it does not already exist (BR-KNW-004)."""
        if utility.has_collection(name):
            logger.debug("Milvus collection '%s' already exists", name)
            return
        schema = CollectionSchema(fields=fields, description=name)
        col = Collection(name=name, schema=schema)
        col.create_index(
            field_name="embedding",
            index_params={"index_type": "AUTOINDEX", "metric_type": "IP"},
        )
        col.load()
        logger.info("Created Milvus collection '%s'", name)

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=8),
        retry=retry_if_exception_type((MilvusException, ConnectionRefusedError, OSError)),
        reraise=True,
    )
    def _upsert_with_retry(self, collection_name: str, record: dict[str, Any]) -> int:
        """Insert one record into Milvus. Returns the assigned primary key (DP-KNW-03)."""
        col = Collection(collection_name)
        # pymilvus insert expects each field as a list
        data = {k: [v] for k, v in record.items()}
        result = col.insert(data)
        col.flush()
        return result.primary_keys[0]

    def index_signal(self, record: dict[str, Any]) -> int:
        """Upsert one signal record into signals_index. Returns Milvus pk."""
        return self._upsert_with_retry("signals_index", record)

    def index_document_chunk(self, record: dict[str, Any]) -> int:
        """Upsert one document chunk into documents_index. Returns Milvus pk."""
        return self._upsert_with_retry("documents_index", record)

    # ------------------------------------------------------------------
    # Search operations
    # ------------------------------------------------------------------

    def search(
        self,
        query_embedding: list[float],
        filters: dict[str, Any] | None,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """
        ANN search across signals_index and documents_index.
        Returns merged list of hit dicts with metadata.
        """
        expr = _build_milvus_expr(filters or {})
        search_params = {"metric_type": "IP", "params": {}}
        output_fields_signals = [
            "signal_id", "source_name", "signal_type", "product_area",
            "sentiment_label", "sentiment_score", "personas", "topics",
        ]
        output_fields_docs = ["document_id", "chunk_index", "source_name", "chunk_text"]

        results: list[dict[str, Any]] = []

        for col_name, id_field, output_fields, rec_type in [
            ("signals_index", "signal_id", output_fields_signals, "SIGNAL"),
            ("documents_index", "document_id", output_fields_docs, "DOCUMENT"),
        ]:
            try:
                col = Collection(col_name)
                col.load()
                hits = col.search(
                    data=[query_embedding],
                    anns_field="embedding",
                    param=search_params,
                    limit=top_k,
                    expr=expr or None,
                    output_fields=output_fields,
                )
                for hit in hits[0]:
                    entity = hit.entity
                    results.append({
                        "record_id": entity.get(id_field, ""),
                        "record_type": rec_type,
                        "source_name": entity.get("source_name", ""),
                        "raw_text": entity.get("chunk_text", ""),
                        "semantic_score": float(hit.distance),
                        "metadata": {f: entity.get(f) for f in output_fields},
                    })
            except MilvusException as exc:
                logger.warning("Milvus search on '%s' failed: %s", col_name, exc)

        return results

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def get_collection_stats(self) -> dict[str, int]:
        """Return row counts for both collections."""
        stats: dict[str, int] = {}
        for name in ("signals_index", "documents_index"):
            try:
                col = Collection(name)
                stats[name] = col.num_entities
            except MilvusException:
                stats[name] = -1
        return stats


# ---------------------------------------------------------------------------
# Helper: build Milvus boolean expr from filter dict
# ---------------------------------------------------------------------------

def _build_milvus_expr(filters: dict[str, Any]) -> str:
    parts: list[str] = []
    if filters.get("source_name"):
        parts.append(f'source_name == "{filters["source_name"]}"')
    if filters.get("signal_type"):
        parts.append(f'signal_type == "{filters["signal_type"]}"')
    if filters.get("product_area"):
        parts.append(f'product_area == "{filters["product_area"]}"')
    if filters.get("date_from"):
        ts = int(filters["date_from"].timestamp() * 1000)
        parts.append(f"indexed_at >= {ts}")
    if filters.get("date_to"):
        ts = int(filters["date_to"].timestamp() * 1000)
        parts.append(f"indexed_at <= {ts}")
    return " && ".join(parts)
