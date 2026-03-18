"""Shared pytest fixtures for UNIT-01 ingestion tests."""
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.base import Base
from ingestion.models import RawDocument, RawSignal, SourceType


# ---------------------------------------------------------------------------
# In-memory SQLite engine for unit tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def test_engine():
    """In-memory SQLite engine. Shared across test session."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def db_session(test_engine):
    """Transactional session — rolled back after each test."""
    connection = test_engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(bind=connection)
    session = Session()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


# ---------------------------------------------------------------------------
# Sample data factories
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_raw_signal():
    return RawSignal(
        id=uuid.uuid4(),
        source_id="JSD-1001",
        source_type=SourceType.JIRA_JSD,
        raw_text="API response latency is too high during peak hours",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def sample_raw_document():
    return RawDocument(
        id=uuid.uuid4(),
        doc_id="CONF-PAGE-001",
        source_type=SourceType.CONFLUENCE,
        title="Q1 2026 Release Notes",
        content_text="This release includes improvements to the reporting module.",
        source_url="https://acme.atlassian.net/wiki/spaces/PROD/pages/CONF-PAGE-001",
        last_modified=datetime(2026, 3, 1, tzinfo=timezone.utc),
        version="5",
    )


@pytest.fixture
def mock_engine():
    return MagicMock()


@pytest.fixture
def mock_requests_get():
    with patch("requests.get") as mock_get:
        yield mock_get


@pytest.fixture
def mock_requests_session():
    with patch("requests.Session") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        yield mock_session
