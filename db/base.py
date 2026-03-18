"""
Shared SQLAlchemy base, engine factory, and session utilities.
Used by all backend units (ingestion, enrichment, knowledge, api).
"""
import os
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Shared declarative base for all SQLAlchemy models."""
    pass


def create_db_engine():
    """
    Create the shared SQLAlchemy engine from DATABASE_URL env var.
    Configured with a minimal connection pool suitable for PoC workloads.
    """
    database_url = os.environ["DATABASE_URL"]
    pool_size = int(os.environ.get("DB_POOL_SIZE", 2))
    max_overflow = int(os.environ.get("DB_MAX_OVERFLOW", 5))
    echo = os.environ.get("LOG_LEVEL", "INFO").upper() == "DEBUG"

    return create_engine(
        database_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=30,
        pool_pre_ping=True,
        echo=echo,
    )


# Module-level engine and session factory — initialised by init_db()
_engine = None
_SessionFactory = None


def init_db():
    """
    Initialise the shared engine and create all tables.
    Call once at application startup before any DB operations.
    """
    global _engine, _SessionFactory

    _engine = create_db_engine()

    # Import all models so their tables are registered with Base.metadata
    import ingestion.models  # noqa: F401

    Base.metadata.create_all(_engine)
    _SessionFactory = sessionmaker(bind=_engine)


def get_engine():
    if _engine is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    return _engine


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Yield a SQLAlchemy Session. Commits on clean exit, rolls back on exception.
    Always closes the session.
    """
    if _SessionFactory is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")

    session: Session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
