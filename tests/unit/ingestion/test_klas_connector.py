"""Tests for COMP-03: KLASConnector — parse error isolation and normalization."""
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from bs4 import BeautifulSoup

from ingestion.connectors.klas_connector import KLASConnector
from ingestion.models import SourceType
from ingestion.retry import KLASSessionError


@pytest.fixture
def connector(mock_engine):
    with patch.dict("os.environ", {
        "KLAS_TARGET_URL": "https://klas.internal/feedback",
        "KLAS_USERNAME": "testuser",
        "KLAS_PASSWORD": "testpass",
    }):
        yield KLASConnector(mock_engine)


class TestKLASNormalization:
    def test_normalize_verbatim(self, connector):
        item = {
            "id": "klas-100",
            "text": "The reporting module is very slow.",
            "date": datetime(2026, 2, 1, tzinfo=timezone.utc),
            "customer_name": "Acme Health",
            "product_area_hint": "Reporting",
        }
        signal = connector._normalize_verbatim(item)
        assert signal.source_id == "klas-100"
        assert signal.source_type == SourceType.KLAS
        assert signal.raw_text == "The reporting module is very slow."
        assert signal.metadata_["customer_name"] == "Acme Health"

    def test_normalize_verbatim_missing_date(self, connector):
        item = {
            "id": "klas-101",
            "text": "Some feedback",
            "date": None,
            "customer_name": None,
            "product_area_hint": None,
        }
        signal = connector._normalize_verbatim(item)
        assert signal.source_id == "klas-101"
        assert signal.created_at is not None


class TestKLASParseDate:
    def test_parse_valid_date(self):
        dt = KLASConnector._parse_date("2026-01-15")
        assert dt is not None
        assert dt.year == 2026

    def test_parse_none_returns_none(self):
        assert KLASConnector._parse_date(None) is None

    def test_parse_invalid_returns_none(self):
        assert KLASConnector._parse_date("not-a-date") is None


class TestKLASParseVerbatimItems:
    def test_parse_returns_empty_for_no_items(self, connector):
        soup = BeautifulSoup("<html><body></body></html>", "lxml")
        items = connector._parse_verbatim_items(soup)
        assert items == []


class TestKLASRunResultOnConnectorError:
    def test_run_returns_failed_on_connection_error(self, connector):
        with patch.object(connector, "_fetch_verbatims", side_effect=Exception("network error")):
            with patch("db.base.get_session") as mock_session_ctx:
                result = connector.run(since=None)
        assert result.status == "FAILED"
        assert result.source_name == "KLAS"
