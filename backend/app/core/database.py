"""SQLAlchemy engine, session factory and declarative base.

Single source of truth for patient data: PostgreSQL via SQLAlchemy.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """Declarative base for all DischargeBridge ORM models."""


def normalized_database_url(url: str | None = None) -> str:
    """Normalize a PostgreSQL URL to the psycopg (v3) driver.

    Accepts ``postgresql://``, ``postgres://`` and ``postgresql+psycopg://`` forms.
    """
    raw = url or settings.DATABASE_URL
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    if raw.startswith("postgresql+psycopg2://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql+psycopg2://"):]
    return raw


def _engine_kwargs() -> dict:
    url = normalized_database_url()
    kwargs: dict = {
        "pool_pre_ping": True,
        "pool_recycle": settings.DB_POOL_RECYCLE_SECONDS,
        "echo": False,
    }
    # SQLite (used by some developer tooling) does not accept pool sizing args.
    if url.startswith("sqlite"):
        return kwargs
    kwargs.update(
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
    )
    return kwargs


engine = create_engine(normalized_database_url(), **_engine_kwargs())
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator:
    """FastAPI dependency that yields a scoped session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
