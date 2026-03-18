"""
Ingestion service entry point.
Initialises logging, database, loads the customer identity map,
starts APScheduler, and blocks until shutdown.
"""
import os
import signal
import sys

from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    from ingestion.logging_config import configure_logging, get_logger
    configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
    logger = get_logger("main")

    logger.info("Product Copilot — Ingestion Service starting")

    # Initialise database (create tables if not exist)
    from db.base import init_db
    init_db()
    logger.info("Database initialised")

    # Build shared engine for orchestration service
    from db.base import get_engine
    engine = get_engine()

    # Instantiate enrichment service (UNIT-02) — bundled in same container (INF-ENC-01)
    from enrichment.enrichment_service import EnrichmentService
    enrichment_service = EnrichmentService(engine=engine)
    logger.info("Enrichment service initialised")

    # Instantiate orchestration service (loads customer identity CSV at init)
    from ingestion.orchestration_service import IngestionOrchestrationService
    orchestration_service = IngestionOrchestrationService(
        engine=engine,
        enrichment_service=enrichment_service,
    )

    # Start APScheduler
    from ingestion.scheduler import IngestionScheduler
    scheduler = IngestionScheduler(orchestration_service)
    scheduler.start()

    # Graceful shutdown on SIGTERM / SIGINT
    def _shutdown(signum, frame):
        logger.info("Shutdown signal received — stopping scheduler")
        scheduler.stop()
        logger.info("Ingestion service stopped")
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info("Ingestion service running. Press Ctrl+C to stop.")

    # Block main thread — APScheduler runs in background threads
    import time
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
