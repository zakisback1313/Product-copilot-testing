"""
COMP-03: KLAS Connector
Scrapes KLAS web interface for customer verbatim feedback.
Implements STR-003: Configure KLAS data source (web scraping).
"""
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

from db.base import get_session
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult
from ingestion.logging_config import get_logger
from ingestion.models import RawSignal, SourceType
from ingestion.retry import KLASSessionError, per_fetch_retry

logger = get_logger("connectors.klas")


class KLASConnector(BaseConnector):
    """Scrapes KLAS feedback verbatims via authenticated web session (DP-02)."""

    @property
    def source_name(self) -> str:
        return "KLAS"

    def _target_url(self) -> str:
        return os.environ["KLAS_TARGET_URL"].rstrip("/")

    def run(self, since: datetime | None) -> ConnectorResult:
        result = ConnectorResult(source_name=self.source_name)
        try:
            signals = self._fetch_verbatims(since)
            result.records_fetched = len(signals)

            with get_session() as session:
                new_count = 0
                for sig in signals:
                    if self._upsert_signal(session, sig):
                        new_count += 1
                        result.new_record_ids.append(str(sig.id))
                result.records_upserted = len(signals)

            logger.info(
                "KLAS complete — fetched %d, upserted %d, new %d",
                result.records_fetched, result.records_upserted, new_count,
            )
            result.status = "SUCCESS"
        except ConnectorError as exc:
            result.status = "FAILED"
            result.error_stage = exc.stage
            result.error_message = str(exc)
            logger.error("KLAS connector failed at stage '%s': %s", exc.stage, exc)
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "fetch"
            result.error_message = f"Unexpected error: {type(exc).__name__}"
            logger.error("KLAS connector unexpected error: %s", exc)

        return result

    @per_fetch_retry
    def _fetch_verbatims(self, since: datetime | None) -> list[RawSignal]:
        """
        Scrape KLAS verbatims with per-fetch-method retry (DP-02).
        Re-establishes login session on every retry attempt.
        """
        session = requests.Session()
        session.headers.update({"User-Agent": "ProductCopilot-Ingestion/1.0"})

        self._login(session)

        signals: list[RawSignal] = []
        page = 1

        while True:
            page_url = f"{self._target_url()}?page={page}"
            try:
                response = session.get(page_url, timeout=self._timeout)
            except requests.exceptions.RequestException as exc:
                raise KLASSessionError(f"KLAS page {page} request failed: {exc}") from exc

            if response.status_code == 401 or response.status_code == 403:
                raise KLASSessionError("KLAS session invalidated mid-scrape")

            if not response.ok:
                raise ConnectorError(
                    f"KLAS page {page} returned HTTP {response.status_code}", stage="fetch"
                )

            soup = BeautifulSoup(response.text, "lxml")
            items = self._parse_verbatim_items(soup)

            if not items:
                logger.info("KLAS pagination complete — no items on page %d", page)
                break

            for idx, item in enumerate(items):
                try:
                    item_date = item.get("date")
                    # Stop pagination if item date is before `since` (BR-014)
                    if since and item_date and item_date < since:
                        logger.info("KLAS reached since boundary at page %d item %d", page, idx)
                        return signals
                    signals.append(self._normalize_verbatim(item))
                except Exception as exc:
                    # Single parse failure does NOT abort the run (BR-015)
                    logger.warning(
                        "KLAS parse error at page %d item %d: %s — skipping", page, idx, exc
                    )

            page += 1

        return signals

    def _login(self, session: requests.Session) -> None:
        """Authenticate with KLAS using form-based login."""
        username = os.environ["KLAS_USERNAME"]
        password = os.environ["KLAS_PASSWORD"]
        login_url = f"{self._target_url()}/login"

        try:
            # Fetch login page to get CSRF token (if present)
            login_page = session.get(login_url, timeout=self._timeout)
            soup = BeautifulSoup(login_page.text, "lxml")
            csrf_input = soup.find("input", {"name": "_csrf"}) or soup.find("input", {"name": "csrf_token"})
            csrf_token = csrf_input["value"] if csrf_input else None

            payload: dict[str, str] = {"username": username, "password": password}
            if csrf_token:
                payload["_csrf"] = csrf_token

            response = session.post(login_url, data=payload, timeout=self._timeout)

            # Simple heuristic: login page redirect or 200 with no "login" in URL = success
            if "login" in response.url.lower() and response.status_code == 200:
                raise KLASSessionError("KLAS login failed — still on login page after POST")

            logger.info("KLAS login successful")
        except KLASSessionError:
            raise
        except Exception as exc:
            raise ConnectorError(f"KLAS login error: {exc}", stage="connection") from exc

    def _parse_verbatim_items(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """
        Parse verbatim items from a KLAS listing page.
        Returns list of dicts with keys: id, text, date, customer_name, product_area_hint.
        Adjust selectors to match actual KLAS HTML structure.
        """
        items = []
        # Generic selectors — adapt to actual KLAS HTML once page structure is known
        for card in soup.select(".verbatim-item, .feedback-row, tr.feedback"):
            try:
                verbatim_id = card.get("data-id") or card.get("id", f"klas-{len(items)}")
                text_el = card.select_one(".verbatim-text, .feedback-text, td.text")
                date_el = card.select_one(".verbatim-date, .feedback-date, td.date")
                customer_el = card.select_one(".customer-name, td.customer")
                product_el = card.select_one(".product-area, td.product")

                text = text_el.get_text(strip=True) if text_el else ""
                date_str = date_el.get_text(strip=True) if date_el else None
                parsed_date = self._parse_date(date_str)

                items.append({
                    "id": str(verbatim_id),
                    "text": text,
                    "date": parsed_date,
                    "customer_name": customer_el.get_text(strip=True) if customer_el else None,
                    "product_area_hint": product_el.get_text(strip=True) if product_el else None,
                })
            except Exception:
                raise  # Let per-item error handling in _fetch_verbatims catch it

        return items

    def _normalize_verbatim(self, item: dict[str, Any]) -> RawSignal:
        """Convert parsed KLAS verbatim to RawSignal."""
        item_date = item.get("date") or datetime.now(timezone.utc)
        return RawSignal(
            id=uuid.uuid4(),
            source_id=item["id"],
            source_type=SourceType.KLAS,
            raw_text=item["text"],
            created_at=item_date,
            updated_at=item_date,
            metadata_={
                "customer_name": item.get("customer_name"),
                "product_area_hint": item.get("product_area_hint"),
            },
        )

    @staticmethod
    def _parse_date(date_str: str | None) -> datetime | None:
        """Attempt to parse common date formats from KLAS pages."""
        if not date_str:
            return None
        from dateutil import parser as dtparser
        try:
            return dtparser.parse(date_str).replace(tzinfo=timezone.utc)
        except Exception:
            return None
