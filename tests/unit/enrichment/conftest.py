"""
Shared fixtures for UNIT-02 enrichment unit tests.
"""

import uuid
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from db.base import Base
from enrichment.models import ThemeCluster
from ingestion.models import RawSignal, SourceType


@pytest.fixture(scope="session")
def db_engine():
    """In-memory SQLite engine with all UNIT-01 + UNIT-02 tables."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Enable UUID support for SQLite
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
def mock_llm():
    """Mock LLMService with configurable return values."""
    mock = MagicMock()
    mock.complete.return_value = '{"label": "BUG", "confidence": 0.9}'
    mock.get_embedding.return_value = [0.1, 0.2, 0.3, 0.4, 0.5]
    return mock


@pytest.fixture
def sample_signal(db_session):
    """A persisted RawSignal record for test use."""
    signal = RawSignal(
        id=uuid.uuid4(),
        source_id="TEST-001",
        source_type=SourceType.JIRA_JSD,
        raw_text="The login button crashes when clicking submit on the care plan page.",
        is_enriched=False,
        ingested_at=datetime.utcnow(),
    )
    db_session.add(signal)
    db_session.flush()
    return signal


@pytest.fixture
def sample_cluster(db_session):
    """A persisted ThemeCluster for test use."""
    cluster = ThemeCluster(
        id=uuid.uuid4(),
        label="Login Issues",
        centroid_embedding=[0.1, 0.2, 0.3, 0.4, 0.5],
        signal_count=3,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db_session.add(cluster)
    db_session.flush()
    return cluster
