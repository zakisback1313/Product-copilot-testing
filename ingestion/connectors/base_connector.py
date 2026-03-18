"""
BaseConnector — shared interface and utilities for all ingestion connectors.
All concrete connectors inherit from this class.
"""
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ingestion.logging_config import get_logger
from ingestion.retry import RetryableHTTPMixin

logger = get_logger("connectors.base")

_CONTENT_MAX_CHARS = 100_000
_TRUNCATION_MARKER = "[CONTENT TRUNCATED — original length: {n} chars]"


class ConnectorError(Exception):
    """
    Raised when a connector fails at a specific stage.
    stage: 'connection' | 'fetch' | 'normalize' | 'write'
    """

    def __init__(self, message: str, stage: str = "fetch") -> None:
        self.stage = stage
        super().__init__(message)


@dataclass
class ConnectorResult:
    """Holds the outcome of a single connector run."""
    source_name: str
    records_fetched: int = 0
    records_upserted: int = 0
    status: str = "SUCCESS"   # SUCCESS | PARTIAL | FAILED
    error_stage: str | None = None
    error_message: str | None = None
    new_record_ids: list = field(default_factory=list)


class BaseConnector(RetryableHTTPMixin, ABC):
    """
    Abstract base class for all ingestion connectors.
    Provides:
    - HTTP retry support (via RetryableHTTPMixin)
    - Configurable timeouts (DP-03)
    - Content truncation utility
    - Upsert helpers
    """

    def __init__(self, engine: Engine) -> None:
        connect_timeout = int(os.environ.get("CONNECTOR_CONNECT_TIMEOUT", 10))
        read_timeout = int(os.environ.get("CONNECTOR_READ_TIMEOUT", 30))
        self._timeout = (connect_timeout, read_timeout)
        self._engine = engine

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Return the canonical source name (matches SourceType enum value)."""

    @abstractmethod
    def run(self, since: datetime | None) -> ConnectorResult:
        """
        Execute a full connector run for the given source.

        Args:
            since: Fetch records updated at or after this timestamp.
                   None means full bootstrap (first-ever run).

        Returns:
            ConnectorResult with counts and status.
        """

    @staticmethod
    def truncate_content(text: str) -> str:
        """Truncate content to 100,000 chars and append marker if exceeded (BR-004)."""
        if len(text) > _CONTENT_MAX_CHARS:
            marker = _TRUNCATION_MARKER.format(n=len(text))
            return text[:_CONTENT_MAX_CHARS] + "\n" + marker
        return text

    def _upsert_signal(self, session: Session, signal) -> bool:
        """
        Upsert a RawSignal by (source_id, source_type). Returns True if new record.
        Validates raw_text is not empty (BR-003).
        """
        from ingestion.models import RawSignal

        if not signal.raw_text or not signal.raw_text.strip():
            logger.warning(
                "Skipping signal %s:%s — empty raw_text (BR-003)",
                signal.source_type, signal.source_id,
            )
            return False

        existing = (
            session.query(RawSignal)
            .filter_by(source_id=signal.source_id, source_type=signal.source_type)
            .first()
        )
        if existing:
            existing.raw_text = signal.raw_text
            existing.updated_at = signal.updated_at
            return False
        else:
            session.add(signal)
            return True

    def _upsert_document(self, session: Session, doc) -> bool:
        """
        Upsert a RawDocument by (doc_id, source_type). Returns True if new record.
        Validates content_text is not empty (BR-003).
        """
        from ingestion.models import RawDocument

        if not doc.content_text or not doc.content_text.strip():
            logger.warning(
                "Skipping document %s:%s — empty content_text (BR-003)",
                doc.source_type, doc.doc_id,
            )
            return False

        existing = (
            session.query(RawDocument)
            .filter_by(doc_id=doc.doc_id, source_type=doc.source_type)
            .first()
        )
        if existing:
            # Version-skip logic (BR-016 for Confluence; general for any versioned doc)
            if doc.version and existing.version == doc.version:
                logger.debug(
                    "Skipping document %s:%s — version unchanged (%s)",
                    doc.source_type, doc.doc_id, doc.version,
                )
                return False
            existing.title = doc.title
            existing.content_text = doc.content_text
            existing.source_url = doc.source_url
            existing.author = doc.author
            existing.last_modified = doc.last_modified
            existing.version = doc.version
            existing.metadata_ = doc.metadata_
            return False
        else:
            session.add(doc)
            return True
