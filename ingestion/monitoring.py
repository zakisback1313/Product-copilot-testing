"""
LC-06: Slow-run duration monitoring for the ingestion pipeline (DP-08).
Tracks wall-clock time for the full pipeline and per-connector runs.
Emits WARNING logs if configurable thresholds are exceeded.
"""
import logging
import os
import time
from contextlib import contextmanager
from typing import Generator

logger = logging.getLogger("ingestion.monitoring")


class RunDurationMonitor:
    """
    Tracks wall-clock duration of pipeline and connector runs.
    Logs INFO on completion and WARNING if slow-run thresholds are exceeded.
    """

    def __init__(
        self,
        pipeline_warn_seconds: int | None = None,
        connector_warn_seconds: int | None = None,
    ) -> None:
        self._pipeline_warn = pipeline_warn_seconds or int(
            os.environ.get("INGESTION_SLOW_RUN_WARN_SECONDS", 3600)
        )
        self._connector_warn = connector_warn_seconds or int(
            os.environ.get("CONNECTOR_SLOW_RUN_WARN_SECONDS", 600)
        )

    @contextmanager
    def track_pipeline(self) -> Generator[None, None, None]:
        """Context manager that tracks total pipeline run duration."""
        start = time.monotonic()
        logger.info("Pipeline run started")
        try:
            yield
        finally:
            elapsed = time.monotonic() - start
            logger.info("Pipeline run complete. Duration: %.1fs", elapsed)
            if elapsed > self._pipeline_warn:
                logger.warning(
                    "Pipeline exceeded slow-run threshold (%ds): %.1fs elapsed",
                    self._pipeline_warn,
                    elapsed,
                )

    @contextmanager
    def track_connector(
        self, source_name: str, fetched: int = 0, upserted: int = 0
    ) -> Generator[None, None, None]:
        """Context manager that tracks a single connector run duration."""
        start = time.monotonic()
        logger.info("Connector %s started", source_name)
        try:
            yield
        finally:
            elapsed = time.monotonic() - start
            logger.info(
                "Connector %s complete. Duration: %.1fs",
                source_name,
                elapsed,
            )
            if elapsed > self._connector_warn:
                logger.warning(
                    "Connector %s exceeded slow-connector threshold (%ds): %.1fs elapsed",
                    source_name,
                    self._connector_warn,
                    elapsed,
                )
