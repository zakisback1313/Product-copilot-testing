"""
COMP-06: IngestionScheduler
APScheduler-based daily ingestion scheduler.
"""
import os

from apscheduler.schedulers.background import BackgroundScheduler

from ingestion.logging_config import get_logger

logger = get_logger("scheduler")


class IngestionScheduler:
    """Wraps APScheduler BackgroundScheduler for daily ingestion runs."""

    def __init__(self, orchestration_service) -> None:
        self._orchestration_service = orchestration_service
        self._scheduler = BackgroundScheduler(timezone="UTC")

    def start(self) -> None:
        """Register daily ingestion job and start the scheduler."""
        schedule_hour = int(os.environ.get("INGESTION_SCHEDULE_HOUR", 2))
        self._scheduler.add_job(
            func=self._orchestration_service.run_all,
            trigger="cron",
            hour=schedule_hour,
            id="daily_ingestion",
            replace_existing=True,
        )
        self._scheduler.start()
        logger.info(
            "Ingestion scheduler started — daily run at %02d:00 UTC", schedule_hour
        )

    def stop(self) -> None:
        """Gracefully shut down the scheduler."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=True)
            logger.info("Ingestion scheduler stopped")
