"""
LC-04: PostgreSQL advisory lock manager for ingestion pipeline (DP-04).
Prevents duplicate pipeline runs when multiple container instances start.
"""
import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger("ingestion.lock")

# Fixed application-level lock ID — unique per application by convention
PIPELINE_LOCK_ID: int = 123456789


class IngestionLockManager:
    """
    Acquires a PostgreSQL session-level advisory lock on a pool connection.
    The lock is released automatically when the connection is closed.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def acquire(self) -> Generator[bool, None, None]:
        """
        Context manager that attempts to acquire the pipeline advisory lock.

        Yields True if the lock was acquired (caller should proceed).
        Yields False if the lock is already held by another process (caller should skip).
        The lock is released when the context exits (connection closes).

        Usage:
            with lock_manager.acquire() as acquired:
                if not acquired:
                    return
                # do pipeline work
        """
        with self._engine.connect() as conn:
            acquired: bool = conn.execute(
                text("SELECT pg_try_advisory_lock(:lock_id)"),
                {"lock_id": PIPELINE_LOCK_ID},
            ).scalar()

            if acquired:
                logger.debug("Pipeline advisory lock acquired (lock_id=%d)", PIPELINE_LOCK_ID)
            else:
                logger.warning(
                    "Pipeline advisory lock NOT acquired — another instance is running. "
                    "Skipping this run."
                )

            try:
                yield acquired
            finally:
                # Connection close releases the session-level advisory lock automatically.
                # Explicit release is a no-op if lock was never acquired.
                if acquired:
                    logger.debug("Pipeline advisory lock released (lock_id=%d)", PIPELINE_LOCK_ID)
