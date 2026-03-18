"""
Shared utilities for the API package.
Provides error sanitisation, custom exceptions, and logger factory.
"""
from ingestion.logging_config import get_logger  # reuse UNIT-01 logger (DP-API-09)

__all__ = [
    "sanitize_error",
    "get_logger",
    "KnowledgeUnavailableError",
    "LLMUnavailableError",
    "QueryValidationError",
]


# ---------------------------------------------------------------------------
# Error sanitisation
# ---------------------------------------------------------------------------

def sanitize_error(exc: Exception) -> str:
    """
    Return a safe, bounded string representation of an exception.
    Truncates message to 200 chars so internal details are never leaked
    in full to callers (SECURITY-15 / DP-API-09).
    """
    return f"{type(exc).__name__}: {str(exc)[:200]}"


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class KnowledgeUnavailableError(RuntimeError):
    """
    Raised when the knowledge layer (search / freshness) is unreachable or
    exhausts all retry attempts (NFR-R01).
    """


class LLMUnavailableError(RuntimeError):
    """
    Raised when the LLM endpoint is unreachable or exhausts all retry
    attempts (NFR-R02).
    """


class QueryValidationError(ValueError):
    """
    Raised when a QueryRequest fails business-rule validation beyond what
    Pydantic v2 covers (BR-Q01 – BR-Q03).
    """
