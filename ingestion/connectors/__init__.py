"""Ingestion connectors package."""
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult

__all__ = ["BaseConnector", "ConnectorError", "ConnectorResult"]
