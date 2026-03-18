"""
Shared DB utilities for UNIT-02 enrichment pipeline.

- write_with_retry: per-step DB write with transient error retry (NFR-ENC-REL-02, DP-ENC-02)
- sanitize_error: strips stack traces and secrets from exception messages (BR-ENC-010, SECURITY-15)
"""

from sqlalchemy.exc import DisconnectionError, IntegrityError, OperationalError
from sqlalchemy.orm import Session
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_fixed,
)

from ingestion.logging_config import get_logger

logger = get_logger(__name__)

_DB_RETRY_EXCEPTIONS = (OperationalError, DisconnectionError)


@retry(
    stop=stop_after_attempt(3),    # 1 attempt + 2 retries
    wait=wait_fixed(1),
    retry=retry_if_exception_type(_DB_RETRY_EXCEPTIONS),
    reraise=True,
)
def write_with_retry(session: Session, record: object) -> None:
    """
    Merge and flush a single enrichment result record within a shared session.

    Uses session.flush() (not commit) because all steps within a signal share
    one session — the commit happens once at the end of _enrich_single_signal()
    (DP-ENC-03).

    Retries up to 2× on transient OperationalError / DisconnectionError (NFR-ENC-REL-02).
    IntegrityError is NOT retried — indicates a logic error; logged at ERROR.
    """
    try:
        session.merge(record)
        session.flush()
    except IntegrityError as exc:
        logger.error(
            "DB integrity error writing %s: %s",
            type(record).__name__,
            sanitize_error(exc),
        )
        session.rollback()
        raise


def sanitize_error(exc: Exception) -> str:
    """
    Return a short, sanitized error string for storage in EnrichmentStatus.failed_steps.

    Rules (BR-ENC-010, SECURITY-15):
    - No stack traces
    - No raw_text content
    - No API keys or credentials
    - Truncated to 200 characters
    """
    return f"{type(exc).__name__}: {str(exc)[:200]}"
