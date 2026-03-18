"""
Shared utilities for the Knowledge Layer.
"""


def sanitize_error(exc: Exception) -> str:
    """Return '{ExcType}: {first 200 chars of message}'. No stack trace."""
    return f"{type(exc).__name__}: {str(exc)[:200]}"


class NoResultsFoundError(Exception):
    """Raised by HybridSearchEngine.search() when both semantic and keyword
    searches return zero results (BR-KNW-016)."""


class CitationValidationError(Exception):
    """Raised by CitationEngine.validate_citations() when a cited record_id
    does not exist in the database (BR-KNW-011)."""
