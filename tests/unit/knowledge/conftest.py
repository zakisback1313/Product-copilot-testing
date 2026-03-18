"""
Shared fixtures for UNIT-03 knowledge layer unit tests.
"""

import uuid
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from db.base import Base
from ingestion.models import RawDocument, RawSignal, SourceType
from knowledge.indexer import MilvusIndexer
from llm.llm_service import LLMService


@pytest.fixture(scope="session")
def db_engine():
    """In-memory SQLite engine with all tables from all units."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    """Transactional session — rolled back after each test."""
    connection = db_engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(bind=connection)
    session = Session()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def mock_milvus():
    """Mock MilvusIndexer with configurable return values."""
    mock = MagicMock(spec=MilvusIndexer)
    mock.index_signal.return_value = 1
    mock.index_document_chunk.return_value = 2
    mock.search.return_value = []
    mock.get_collection_stats.return_value = {"signals_index": 0, "documents_index": 0}
    return mock


@pytest.fixture
def mock_llm():
    """Mock LLMService returning a fixed 1536-dim embedding."""
    mock = MagicMock(spec=LLMService)
    mock.get_embedding.return_value = [0.1] * 1536
    return mock


@pytest.fixture
def sample_signal(db_session):
    """A persisted RawSignal for use in knowledge tests."""
    signal = RawSignal(
        id=uuid.uuid4(),
        source_id="TEST-KNW-001",
        source_type=SourceType.JIRA_JSD,
        raw_text="test signal for knowledge indexing",
        is_enriched=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        ingested_at=datetime.utcnow(),
    )
    db_session.add(signal)
    db_session.flush()
    return signal


@pytest.fixture
def sample_document(db_session):
    """A persisted RawDocument with two paragraphs for chunking tests."""
    doc = RawDocument(
        id=uuid.uuid4(),
        doc_id="DOC-KNW-001",
        source_type=SourceType.CONFLUENCE,
        title="Test Knowledge Document",
        content_text="para one\n\npara two",
        last_modified=datetime.utcnow(),
        ingested_at=datetime.utcnow(),
    )
    db_session.add(doc)
    db_session.flush()
    return doc
