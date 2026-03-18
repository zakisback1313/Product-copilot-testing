"""
Tests for FreshnessTracker (knowledge/freshness_tracker.py).
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from knowledge.freshness_tracker import FreshnessTracker
from knowledge.models import FreshnessRun, SourceFreshness


def _ts(hours_ago: int) -> datetime:
    """Return naive UTC datetime N hours in the past."""
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# record_refresh — dual-write (BR-KNW-014)
# ---------------------------------------------------------------------------

def test_record_refresh_upserts_source_freshness(db_session, db_engine):
    tracker = FreshnessTracker(db_engine)
    tracker.record_refresh("JIRA", _ts(1), record_count=5)

    row = db_session.get(SourceFreshness, "JIRA")
    assert row is not None
    assert row.record_count == 5
    assert row.is_stale is False


def test_record_refresh_appends_freshness_run(db_session, db_engine):
    """Two record_refresh() calls → one SourceFreshness row + two FreshnessRun rows (BR-KNW-014)."""
    tracker = FreshnessTracker(db_engine)
    tracker.record_refresh("Confluence", _ts(2), record_count=3)
    tracker.record_refresh("Confluence", _ts(1), record_count=7)

    db_session.expire_all()
    freshness = db_session.get(SourceFreshness, "Confluence")
    runs = db_session.query(FreshnessRun).filter_by(source_name="Confluence").all()

    assert freshness is not None
    assert len(runs) == 2


# ---------------------------------------------------------------------------
# is_stale / get_freshness — staleness rules (BR-KNW-012)
# ---------------------------------------------------------------------------

def test_get_freshness_stale_for_old_source(db_engine):
    """Source refreshed 25h ago → is_stale=True (BR-KNW-012)."""
    tracker = FreshnessTracker(db_engine)
    tracker.record_refresh("KLAS", _ts(25), record_count=1)

    status = tracker.get_freshness("KLAS")
    assert status.is_stale is True


def test_get_freshness_fresh_for_recent_source(db_engine):
    """Source refreshed 1h ago → is_stale=False."""
    tracker = FreshnessTracker(db_engine)
    tracker.record_refresh("Salesforce", _ts(1), record_count=10)

    status = tracker.get_freshness("Salesforce")
    assert status.is_stale is False


def test_get_freshness_unknown_source_is_stale(db_engine):
    """Unknown source → is_stale=True (BR-KNW-012)."""
    tracker = FreshnessTracker(db_engine)
    status = tracker.get_freshness("NONEXISTENT_SOURCE_XYZ")
    assert status.is_stale is True
    assert status.last_refreshed_at is None


# ---------------------------------------------------------------------------
# display_label format (BR-KNW-013)
# ---------------------------------------------------------------------------

def test_display_label_format(db_engine):
    """display_label matches 'Data as of YYYY-MM-DD HH:MM UTC' (BR-KNW-013)."""
    tracker = FreshnessTracker(db_engine)
    ts = datetime(2024, 3, 15, 10, 30, 0)
    tracker.record_refresh("LabelTest", ts, record_count=1)

    status = tracker.get_freshness("LabelTest")
    assert status.display_label == "Data as of 2024-03-15 10:30 UTC"


def test_display_label_unknown_source():
    """Unknown source display_label is 'Data freshness unknown'."""
    from knowledge.freshness_tracker import _format_label
    label = _format_label(None)
    assert label == "Data freshness unknown"
