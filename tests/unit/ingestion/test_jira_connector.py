"""Tests for COMP-01: JIRAConnector."""
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from ingestion.connectors.jira_connector import JIRAConnector
from ingestion.models import SourceType


@pytest.fixture
def connector(mock_engine):
    with patch.dict("os.environ", {
        "JIRA_BASE_URL": "https://acme.atlassian.net",
        "JIRA_API_TOKEN": "test-token",
        "JIRA_USER_EMAIL": "test@acme.com",
        "JIRA_JSD_PROJECT": "JSD",
        "JIRA_IPD_PROJECT": "IPD",
    }):
        yield JIRAConnector(mock_engine)


class TestJIRAConnectorNormalization:
    def test_normalize_ticket_extracts_summary_and_description(self, connector):
        issue = {
            "key": "JSD-42",
            "fields": {
                "summary": "Login page crashes on mobile",
                "description": {
                    "type": "doc",
                    "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Steps to reproduce: open mobile browser"}]}],
                },
                "created": "2026-01-15T10:00:00.000+0000",
                "updated": "2026-03-01T12:00:00.000+0000",
            },
        }
        signal = connector._normalize_ticket(issue)
        assert signal.source_id == "JSD-42"
        assert signal.source_type == SourceType.JIRA_JSD
        assert "Login page crashes" in signal.raw_text
        assert "Steps to reproduce" in signal.raw_text

    def test_normalize_idea_creates_raw_document(self, connector):
        issue = {
            "key": "IPD-10",
            "fields": {
                "summary": "Add bulk export feature",
                "description": None,
                "created": "2026-02-01T09:00:00.000+0000",
                "updated": "2026-02-20T09:00:00.000+0000",
                "reporter": {"displayName": "Jane PM"},
                "status": {"name": "Open"},
                "priority": {"name": "High"},
            },
        }
        doc = connector._normalize_idea(issue)
        assert doc.doc_id == "IPD-10"
        assert doc.source_type == SourceType.JIRA_IPD
        assert doc.title == "Add bulk export feature"
        assert doc.author == "Jane PM"
        assert "IPD-10" in doc.source_url

    def test_normalize_ticket_empty_description_uses_summary(self, connector):
        issue = {
            "key": "JSD-99",
            "fields": {
                "summary": "Summary only",
                "description": None,
                "created": "2026-01-01T00:00:00.000+0000",
                "updated": "2026-01-01T00:00:00.000+0000",
            },
        }
        signal = connector._normalize_ticket(issue)
        assert signal.raw_text == "Summary only"


class TestJIRAExtractText:
    def test_extract_text_from_adf(self):
        adf = {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "Hello "},
                        {"type": "text", "text": "world"},
                    ],
                }
            ],
        }
        result = JIRAConnector._extract_text(adf)
        assert "Hello" in result
        assert "world" in result

    def test_extract_text_from_string(self):
        assert JIRAConnector._extract_text("plain text") == "plain text"

    def test_extract_text_from_none(self):
        assert JIRAConnector._extract_text(None) == ""


class TestJIRAParseDatetime:
    def test_parse_iso_datetime(self):
        dt = JIRAConnector._parse_dt("2026-03-15T10:30:00.000+0000")
        assert dt.tzinfo is not None
        assert dt.year == 2026

    def test_parse_none_returns_now(self):
        dt = JIRAConnector._parse_dt(None)
        assert dt.tzinfo is not None
