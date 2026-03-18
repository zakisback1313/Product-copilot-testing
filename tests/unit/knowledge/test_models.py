"""
Tests for UNIT-03 SQLAlchemy ORM models:
  - IndexingStatus, SourceFreshness, FreshnessRun
"""

import uuid
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from knowledge.models import (
    FreshnessRun,
    FreshnessTrigger,
    IndexingStatus,
    IndexingStatusEnum,
    RecordType,
    SourceFreshness,
)


def test_indexing_status_create_and_retrieve(db_session):
    """IndexingStatus can be created with PENDING status and retrieved."""
    record_id = uuid.uuid4()
    status = IndexingStatus(
        id=uuid.uuid4(),
        record_id=record_id,
        record_type=RecordType.SIGNAL,
        status=IndexingStatusEnum.PENDING,
        attempt_count=1,
    )
    db_session.add(status)
    db_session.flush()

    fetched = db_session.get(IndexingStatus, status.id)
    assert fetched is not None
    assert fetched.record_id == record_id
    assert fetched.status == IndexingStatusEnum.PENDING
    assert fetched.record_type == RecordType.SIGNAL


def test_source_freshness_upsert_overwrites(db_session):
    """SourceFreshness merge (upsert) overwrites the previous row."""
    row = SourceFreshness(
        source_name="JIRA",
        last_refreshed_at=datetime(2024, 1, 1),
        record_count=10,
        is_stale=False,
    )
    db_session.add(row)
    db_session.flush()

    updated = SourceFreshness(
        source_name="JIRA",
        last_refreshed_at=datetime(2024, 6, 1),
        record_count=50,
        is_stale=False,
    )
    db_session.merge(updated)
    db_session.flush()

    fetched = db_session.get(SourceFreshness, "JIRA")
    assert fetched.record_count == 50
    assert fetched.last_refreshed_at == datetime(2024, 6, 1)


def test_freshness_run_append_only(db_session):
    """Two FreshnessRun inserts produce two distinct rows (append-only)."""
    for _ in range(2):
        db_session.add(FreshnessRun(
            id=uuid.uuid4(),
            source_name="Confluence",
            refreshed_at=datetime.utcnow(),
            record_count=5,
            triggered_by=FreshnessTrigger.SCHEDULED,
        ))
    db_session.flush()

    runs = db_session.query(FreshnessRun).filter_by(source_name="Confluence").all()
    assert len(runs) == 2


def test_indexing_status_unique_constraint(db_session):
    """Duplicate (record_id, record_type) raises IntegrityError."""
    record_id = uuid.uuid4()
    db_session.add(IndexingStatus(
        id=uuid.uuid4(),
        record_id=record_id,
        record_type=RecordType.SIGNAL,
        status=IndexingStatusEnum.INDEXED,
        attempt_count=1,
    ))
    db_session.flush()

    db_session.add(IndexingStatus(
        id=uuid.uuid4(),
        record_id=record_id,
        record_type=RecordType.SIGNAL,
        status=IndexingStatusEnum.FAILED,
        attempt_count=2,
    ))
    with pytest.raises(IntegrityError):
        db_session.flush()
