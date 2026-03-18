"""
LC-01: Logging configuration for the ingestion service.
Configures stdout plain-text logging with credential redaction.
"""
import logging
import os
import re
import sys

# Patterns that must never appear in log output (BR-030, SECURITY-03)
_SENSITIVE_PATTERNS = [
    re.compile(r"(Authorization:\s*)\S+", re.IGNORECASE),
    re.compile(r"(Bearer\s+)\S+", re.IGNORECASE),
    re.compile(r"(api[_-]?key[\"'\s:=]+)\S+", re.IGNORECASE),
    re.compile(r"(password[\"'\s:=]+)\S+", re.IGNORECASE),
    re.compile(r"(secret[\"'\s:=]+)\S+", re.IGNORECASE),
    re.compile(r"(token[\"'\s:=]+)\S+", re.IGNORECASE),
]


class SensitiveDataFilter(logging.Filter):
    """Redacts credential patterns from all log records at every level."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(str(record.msg))
        record.args = tuple(_redact(str(a)) for a in record.args) if record.args else record.args
        return True


def _redact(text: str) -> str:
    for pattern in _SENSITIVE_PATTERNS:
        text = pattern.sub(r"\1[REDACTED]", text)
    return text


def configure_logging(level: str = "INFO") -> None:
    """
    Set up the ingestion logger hierarchy.
    Writes to stdout in plain-text format.
    Call once at application startup.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s — %(message)s")
    )
    handler.addFilter(SensitiveDataFilter())

    log_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger("ingestion")
    root_logger.setLevel(log_level)
    root_logger.addHandler(handler)
    root_logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a named logger under the ingestion hierarchy."""
    return logging.getLogger(f"ingestion.{name}")
