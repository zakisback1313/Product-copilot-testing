"""Tests for SVC-01: IngestionOrchestrationService."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch, call
from uuid import uuid4

import pytest

from ingestion.connectors.base_connector import ConnectorResult
from ingestion.models import FreshnessStatus, IngestionStatus, RunType


@pytest.fixture
def mock_connectors():
    connectors = []
    for name in ["JIRA", "SALESFORCE", "KLAS", "CONFLUENCE", "GOOGLE_DRIVE"]:
        c = MagicMock()
        c.source_name = name
        c.run.return_value = ConnectorResult(
            source_name=name,
            records_fetched=10,
            records_upserted=10,
            status="SUCCESS",
        )
        connectors.append(c)
    return connectors


@pytest.fixture
def service(mock_engine, mock_connectors):
    """IngestionOrchestrationService with mocked connectors and DB."""
    with patch("ingestion.orchestration_service.JIRAConnector"), \
         patch("ingestion.orchestration_service.SalesforceConnector"), \
         patch("ingestion.orchestration_service.KLASConnector"), \
         patch("ingestion.orchestration_service.ConfluenceConnector"), \
         patch("ingestion.orchestration_service.GoogleDriveConnector"), \
         patch("ingestion.orchestration_service.get_session") as mock_sess, \
         patch("ingestion.orchestration_service.IngestionLockManager") as MockLock, \
         patch("ingestion.orchestration_service.AlertWebhookService") as MockAlert:

        mock_sess.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_sess.return_value.__exit__ = MagicMock(return_value=False)

        # Lock always grants
        MockLock.return_value.acquire.return_value.__enter__ = MagicMock(return_value=True)
        MockLock.return_value.acquire.return_value.__exit__ = MagicMock(return_value=False)

        from ingestion.orchestration_service import IngestionOrchestrationService
        svc = IngestionOrchestrationService(mock_engine)
        svc._connectors = mock_connectors
        svc._alert_service = MockAlert.return_value
        yield svc


class TestRunAll:
    def test_all_connectors_called(self, service, mock_connectors):
        with patch.object(service, "_run_connector", side_effect=lambda c, rt: ConnectorResult(source_name=c.source_name)) as mock_run:
            service.run_all()
            assert mock_run.call_count == 5

    def test_one_failed_connector_does_not_abort_pipeline(self, service, mock_connectors):
        """Failure of one connector must not stop subsequent connectors (BR-022)."""
        call_order = []

        def run_connector_side_effect(connector, run_type):
            call_order.append(connector.source_name)
            if connector.source_name == "SALESFORCE":
                return ConnectorResult(source_name="SALESFORCE", status="FAILED")
            return ConnectorResult(source_name=connector.source_name, status="SUCCESS")

        with patch.object(service, "_run_connector", side_effect=run_connector_side_effect):
            results = service.run_all()

        # All 5 connectors should have been called despite SALESFORCE failure
        assert len(call_order) == 5
        assert "KLAS" in call_order
        assert "CONFLUENCE" in call_order

    def test_lock_not_acquired_returns_empty(self, service):
        """If advisory lock is not acquired, run_all returns empty list."""
        service._lock_manager.acquire.return_value.__enter__ = MagicMock(return_value=False)
        results = service.run_all()
        assert results == []


class TestRunSource:
    def test_rate_limit_raises_error(self, service):
        from ingestion.orchestration_service import RateLimitError
        with patch.object(service, "_is_rate_limited", return_value=True):
            with pytest.raises(RateLimitError):
                service.run_source("JIRA")

    def test_unknown_source_raises_value_error(self, service):
        with patch.object(service, "_is_rate_limited", return_value=False):
            with pytest.raises(ValueError, match="Unknown source"):
                service.run_source("NONEXISTENT_SOURCE")

    def test_concurrent_run_guard(self, service, mock_connectors):
        """If source is already RUNNING, skip and return FAILED result (BR-025)."""
        with patch.object(service, "_is_rate_limited", return_value=False), \
             patch.object(service, "_is_already_running", return_value=True):
            result = service._run_connector(mock_connectors[0], RunType.MANUAL)
        assert result.status == "FAILED"
        assert "concurrent" in result.error_message.lower()


class TestStaleAlert:
    def test_alert_called_on_failed_run(self, service, mock_connectors):
        failed_connector = mock_connectors[0]
        failed_result = ConnectorResult(
            source_name="JIRA",
            status="FAILED",
            error_stage="fetch",
            error_message="Connection refused",
        )
        with patch.object(service, "_is_rate_limited", return_value=False), \
             patch.object(service, "_is_already_running", return_value=False), \
             patch.object(service, "_get_last_run_at", return_value=None), \
             patch.object(service, "_create_ingestion_run"), \
             patch.object(service, "_complete_ingestion_run"), \
             patch.object(service, "_update_source_freshness"), \
             patch.object(service, "_is_stale", return_value=True), \
             patch.object(service, "_get_last_successful_run_at", return_value=None), \
             patch.object(failed_connector, "run", return_value=failed_result):

            service._run_connector(failed_connector, RunType.SCHEDULED)

        service._alert_service.notify_stale.assert_called_once()
        call_args = service._alert_service.notify_stale.call_args[1]
        assert call_args["source_name"] == "JIRA"
        assert call_args["error_message"] == "Connection refused"
