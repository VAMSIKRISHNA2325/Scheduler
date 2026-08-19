"""Serverless-safe SQLAlchemy engine construction and readiness probe."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.errors import DependencyUnavailableError


def normalize_database_url(database_url: str) -> str:
    """Select the installed psycopg 3 dialect for conventional PostgreSQL URLs."""
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    return database_url


def build_engine(settings: Settings) -> Engine:
    if not settings.database_url:
        raise DependencyUnavailableError("database configuration")
    return create_engine(
        normalize_database_url(settings.database_url),
        poolclass=NullPool,
        pool_pre_ping=False,
        connect_args={
            "connect_timeout": settings.db_connect_timeout_seconds,
            "prepare_threshold": None,
            "options": f"-c statement_timeout={settings.db_statement_timeout_ms}",
        },
    )


def probe_database(settings: Settings) -> None:
    engine = build_engine(settings)
    try:
        with engine.connect() as connection:
            connection.execute(text("select 1"))
    except Exception as exc:
        raise DependencyUnavailableError("database") from exc
    finally:
        engine.dispose()
