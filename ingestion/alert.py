"""
LC-05: Best-effort webhook alerting for stale source notifications (DP-06).
Sends a JSON POST to ALERT_WEBHOOK_URL when a source goes STALE.
Never raises — webhook failure must not affect ingestion run status.
"""
import logging
import os
from datetime import datetime
from uuid import UUID

import requests

logger = logging.getLogger("ingestion.alert")

_WEBHOOK_TIMEOUT = 5  # seconds — hardcoded, not configurable for PoC


class AlertWebhookService:
    """
    Delivers stale-source notifications to a configured webhook URL.
    Compatible with Slack incoming webhooks and similar HTTP endpoints.
    """

    def notify_stale(
        self,
        source_name: str,
        last_success_at: datetime | None,
        run_id: UUID,
        error_message: str | None,
    ) -> None:
        """
        Send a stale-source alert. Best-effort — never raises.
        No-op with WARNING log if ALERT_WEBHOOK_URL is not configured.

        Payload fields comply with BR-021 (no credentials, no stack traces).
        """
        url = os.environ.get("ALERT_WEBHOOK_URL", "").strip()

        if not url:
            logger.warning(
                "Source %s is STALE — no ALERT_WEBHOOK_URL configured, skipping webhook",
                source_name,
            )
            return

        payload = {
            "source": source_name,
            "status": "STALE",
            "last_success": last_success_at.isoformat() if last_success_at else None,
            "run_id": str(run_id),
            "error": error_message,
        }

        try:
            response = requests.post(url, json=payload, timeout=_WEBHOOK_TIMEOUT)
            response.raise_for_status()
            logger.info("Stale alert sent for %s (run_id=%s)", source_name, run_id)
        except requests.exceptions.Timeout:
            logger.warning(
                "Alert webhook timed out for %s after %ds", source_name, _WEBHOOK_TIMEOUT
            )
        except requests.exceptions.RequestException as exc:
            logger.warning("Alert webhook delivery failed for %s: %s", source_name, exc)
        except Exception as exc:
            logger.warning("Unexpected error sending alert for %s: %s", source_name, exc)
