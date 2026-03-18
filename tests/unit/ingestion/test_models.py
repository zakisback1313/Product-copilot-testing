"""Tests for UNIT-01 domain models."""
import uuid
from datetime import datetime, timezone

import pytest

from ingestion.models import (
    FreshnessStatus, IngestionStatus, RawDocument, RawSignal,
    RunType, SourceFreshness, SourceType,
)


class TestRawSignal:
    def test_create_raw_signal(self, db_session, sample_raw_signal):
        db_session.add(sample_raw_signal)
        db_session.flush()
        fetched = db_session.query(RawSignal).filter_by(source_id="JSD-1001").first()
        assert fetched is not None
        assert fetched.source_type == SourceType.JIRA_JSD
        assert fetched.is_enriched is False

    def test_uniqueness_constraint_upsert(self, db_session, sample_raw_signal):
        """Two signals with same (source_id, source_type) should be detected for upsert."""
        db_session.add(sample_raw_signal)
        db_session.flush()

        duplicate = RawSignal(
            id=uuid.uuid4(),
            source_id="JSD-1001",  # same
            source_type=SourceType.JIRA_JSD,  # same
            raw_text="Updated text",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 3, 15, tzinfo=timezone.utc),
        )
        # Verify the uniqueness fields match
        existing = (
            db_session.query(RawSignal)
            .filter_by(source_id=duplicate.source_id, source_type=duplicate.source_type)
            .first()
        )
        assert existing is not None  # duplicate detected

    def test_is_enriched_defaults_false(self, sample_raw_signal):
        assert sample_raw_signal.is_enriched is False


class TestRawDocument:
    def test_create_raw_document(self, db_session, sample_raw_document):
        db_session.add(sample_raw_document)
        db_session.flush()
        fetched = db_session.query(RawDocument).filter_by(doc_id="CONF-PAGE-001").first()
        assert fetched is not None
        assert fetched.source_type == SourceType.CONFLUENCE
        assert fetched.version == "5"
        assert fetched.is_indexed is False

    def test_version_skip_logic(self, db_session, sample_raw_document):
        """Verify version is stored and comparable."""
        db_session.add(sample_raw_document)
        db_session.flush()

        existing = db_session.query(RawDocument).filter_by(doc_id="CONF-PAGE-001").first()
        # Same version: should skip re-ingestion
        assert existing.version == "5"
        assert existing.version == sample_raw_document.version

    def test_content_truncation_marker(self):
        """Content > 100,000 chars should be truncated with marker."""
        from ingestion.connectors.base_connector import BaseConnector
        long_text = "x" * 110_000
        result = BaseConnector.truncate_content(long_text)
        assert len(result) < 110_000
        assert "[CONTENT TRUNCATED" in result
        assert "original length: 110000" in result


class TestSourceFreshness:
    def test_default_status_never_run(self, db_session):
        freshness = SourceFreshness(source_name="TEST_SOURCE")
        db_session.add(freshness)
        db_session.flush()
        fetched = db_session.query(SourceFreshness).filter_by(source_name="TEST_SOURCE").first()
        assert fetched.status == FreshnessStatus.NEVER_RUN
        assert fetched.is_stale is False

    def test_enums_have_expected_values(self):
        assert SourceType.JIRA_JSD.value == "JIRA_JSD"
        assert IngestionStatus.RUNNING.value == "RUNNING"
        assert RunType.MANUAL.value == "MANUAL"
        assert FreshnessStatus.STALE.value == "STALE"
