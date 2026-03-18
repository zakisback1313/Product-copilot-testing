"""Tests for COMP-02: SalesforceConnector — identity map and normalization."""
import csv
import io
import os
from unittest.mock import MagicMock, patch

import pytest

from ingestion.connectors.salesforce_connector import SalesforceConnector
from ingestion.models import SourceType


_CROSSWALK_CSV = """sf_account_id,sf_account_name,jsd_customer_id,jsd_customer_name,match_type,confidence_score
ACC001,Acme Health,JSD-001,Acme,DETERMINISTIC,1.0
ACC002,Bright Care Network,JSD-002,Bright Care,INFERRED,0.8
ACC003,Low Confidence Corp,JSD-003,Low,INFERRED,0.3
"""


@pytest.fixture
def connector_with_map(mock_engine, tmp_path):
    """SalesforceConnector with a real temporary crosswalk CSV."""
    csv_path = tmp_path / "customer_identity_map.csv"
    csv_path.write_text(_CROSSWALK_CSV)

    with patch.dict("os.environ", {
        "SF_INSTANCE_URL": "https://acme.my.salesforce.com",
        "SF_CLIENT_ID": "client_id",
        "SF_CLIENT_SECRET": "client_secret",
    }):
        with patch(
            "ingestion.connectors.salesforce_connector._CROSSWALK_PATH",
            str(csv_path),
        ):
            connector = SalesforceConnector(mock_engine)
            yield connector


class TestCustomerIdentityMap:
    def test_exact_id_match(self, connector_with_map):
        meta = connector_with_map._apply_identity_map("ACC001", "Acme Health")
        assert meta["jsd_customer_id"] == "JSD-001"
        assert meta["jsd_match_status"] == "matched"
        assert meta["jsd_match_confidence"] == "high"

    def test_case_insensitive_name_match(self, connector_with_map):
        meta = connector_with_map._apply_identity_map("UNKNOWN", "bright care network")
        assert meta["jsd_customer_id"] == "JSD-002"
        assert meta["jsd_match_status"] == "matched_by_name"

    def test_unmatched_returns_correct_status(self, connector_with_map):
        meta = connector_with_map._apply_identity_map("UNKNOWN_ID", "Unknown Company")
        assert meta["jsd_match_status"] == "unmatched"
        assert "jsd_customer_id" not in meta

    def test_low_confidence_flagged(self, connector_with_map):
        meta = connector_with_map._apply_identity_map("ACC003", "Low Confidence Corp")
        assert meta["jsd_match_confidence"] == "low"


class TestSalesforceNormalization:
    def test_normalize_opportunity(self, connector_with_map):
        record = {
            "Id": "006EXAMPLE",
            "Name": "Acme Q1 Deal",
            "StageName": "Closed Lost",
            "CloseDate": "2026-03-01",
            "AccountId": "ACC001",
            "AccountName": "Acme Health",
            "Description": "Customer chose a competitor.",
            "Reason__c": "Price",
            "Product__c": "Analytics",
        }
        signal = connector_with_map._normalize_opportunity(record)
        assert signal.source_id == "006EXAMPLE"
        assert signal.source_type == SourceType.SALESFORCE
        assert "Acme Q1 Deal" in signal.raw_text
        assert "Price" in signal.raw_text
        assert signal.metadata_["jsd_customer_id"] == "JSD-001"
