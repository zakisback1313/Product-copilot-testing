"""
Unit tests for AdminService (api/admin/admin_service.py).

Tests:
  - trigger_refresh(): rate limit active → RefreshResult(status="rate_limited")
  - trigger_refresh(): already running in DB → RefreshResult(status="already_running")
  - trigger_refresh(): success → RefreshResult(status="triggered")
  - submit_override(): invalid label → raises ValueError
  - submit_override(): valid label → calls DB update (no error)
  - submit_override(): second override on same signal → no error (BR-A05)
  - get_pipeline_metrics(): enrichment_rate < 80% → alert_level="warning"
  - get_pipeline_metrics(): enrichment_rate < 60% → alert_level="critical"
  - get_pipeline_metrics(): enrichment_rate ≥ 80% → alert_level="ok"
"""
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch, call

from api.admin.admin_service import AdminService, _RATE_LIMIT_SECONDS
from api.admin.schemas import ClassificationOverrideRequest


@pytest.fixture
def admin():
    return AdminService(milvus_client=None)


# ---------------------------------------------------------------------------
# trigger_refresh()
# ---------------------------------------------------------------------------

def test_trigger_refresh_rate_limited(admin):
    """Active rate limit → status='rate_limited'."""
    source = "SALESFORCE"
    admin._manual_trigger_times[source] = datetime.now(tz=timezone.utc)
    result = admin._is_rate_limited(source)
    assert result[0] is True  # is_limited

    # Full method test via mock DB + httpx
    with patch("api.admin.admin_service.get_session") as mock_session, \
         patch("api.admin.admin_service.httpx.Client"):
        result = admin.trigger_refresh(source)

    assert result.status == "rate_limited"
    assert result.next_eligible_at is not None


def test_trigger_refresh_already_running(admin):
    """DB has RUNNING row → status='already_running'."""
    source = "JIRA_JSD"

    mock_running_row = MagicMock()  # truthy → already running
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value.fetchone.return_value = mock_running_row

    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        result = admin.trigger_refresh(source)

    assert result.status == "already_running"


def test_trigger_refresh_success(admin):
    """No rate limit, no running row, httpx POST succeeds → status='triggered'."""
    source = "CONFLUENCE"

    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value.fetchone.return_value = None  # not running

    mock_response = MagicMock()
    mock_response.status_code = 202

    with patch("api.admin.admin_service.get_session", return_value=mock_conn), \
         patch("api.admin.admin_service.httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_response
        mock_client_cls.return_value = mock_client

        result = admin.trigger_refresh(source)

    assert result.status == "triggered"
    assert result.triggered_at is not None
    assert source in admin._manual_trigger_times


# ---------------------------------------------------------------------------
# submit_override()
# ---------------------------------------------------------------------------

def test_submit_override_invalid_label_raises(admin):
    """Invalid label → ValueError raised (BR-A06)."""
    with pytest.raises(ValueError, match="Invalid label"):
        admin.submit_override(
            "signal-123",
            ClassificationOverrideRequest(new_label="INVALID", override_by="admin"),
        )


def test_submit_override_valid_label_succeeds(admin):
    """Valid label, existing signal → DB update called, no exception."""
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value.fetchone.return_value = MagicMock()  # signal exists

    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        admin.submit_override(
            "signal-123",
            ClassificationOverrideRequest(new_label="BUG", override_by="admin_user"),
        )

    # Second UPDATE call was made (first SELECT, second UPDATE)
    assert mock_conn.execute.call_count == 2


def test_submit_override_second_override_no_error(admin):
    """Submitting a second override on the same signal does not raise (BR-A05)."""
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value.fetchone.return_value = MagicMock()

    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        admin.submit_override(
            "signal-123",
            ClassificationOverrideRequest(new_label="BUG", override_by="admin_user"),
        )
        # Second override — same signal, different label
        admin.submit_override(
            "signal-123",
            ClassificationOverrideRequest(new_label="ENHANCEMENT", override_by="admin_user"),
        )


def test_submit_override_signal_not_found_raises(admin):
    """Signal not found in DB → LookupError."""
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value.fetchone.return_value = None  # not found

    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        with pytest.raises(LookupError):
            admin.submit_override(
                "nonexistent-signal",
                ClassificationOverrideRequest(new_label="BUG", override_by="admin"),
            )


# ---------------------------------------------------------------------------
# get_pipeline_metrics() — alert_level
# ---------------------------------------------------------------------------

def _mock_session_for_metrics(enrich_total, enrich_success):
    """Build mock get_session that returns specified enrichment counts."""
    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)

    # execute().scalar() is called multiple times; return values in order
    scalars = iter([
        0,               # signal_count
        0,               # document_count
        enrich_total,    # enrich_total
        enrich_success,  # enrich_success
        0,               # override_count
        0.0,             # avg_duration
        None,            # last_run
        0,               # failed_count
    ])
    mock_conn.execute.return_value.scalar.side_effect = lambda: next(scalars)
    mock_conn.execute.return_value.mappings.return_value.all.return_value = []
    return mock_conn


def test_metrics_enrichment_rate_below_60_critical():
    admin = AdminService(milvus_client=None)
    mock_conn = _mock_session_for_metrics(enrich_total=10, enrich_success=5)  # 50%
    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        result = admin.get_pipeline_metrics()
    assert result.alert_level == "critical"


def test_metrics_enrichment_rate_between_60_and_80_warning():
    admin = AdminService(milvus_client=None)
    mock_conn = _mock_session_for_metrics(enrich_total=10, enrich_success=7)  # 70%
    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        result = admin.get_pipeline_metrics()
    assert result.alert_level == "warning"


def test_metrics_enrichment_rate_above_80_ok():
    admin = AdminService(milvus_client=None)
    mock_conn = _mock_session_for_metrics(enrich_total=10, enrich_success=9)  # 90%
    with patch("api.admin.admin_service.get_session", return_value=mock_conn):
        result = admin.get_pipeline_metrics()
    assert result.alert_level == "ok"
