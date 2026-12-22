"""Pytest fixtures for the DischargeBridge BD backend.

Strategy (mirrors the proven WellNest approach, adapted):
- tests run against a **real PostgreSQL** test database (never SQLite),
- schema is created by running Alembic migrations once per session,
- every test starts from an empty database (TRUNCATE ... CASCADE),
- each test process can point at its own database via TEST_DATABASE_URL so
  parallel test runs never collide,
- the Groq provider is never called (AI tests monkeypatch the client).

IMPORTANT: the environment is configured *before* the app is imported.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator

# --- Environment must be set before any app import ------------------------
_TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/dischargebridge_test",
)
os.environ["DATABASE_URL"] = _TEST_DB_URL
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-only-secret-key-do-not-use-in-production"
# Generous limits so ordinary tests never trip rate limiting; dedicated
# rate-limit tests monkeypatch these values down.
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["API_RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["AI_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["GROQ_API_KEY"] = ""
os.environ["AI_API_KEY"] = ""  # never let a real provider key reach the tests
os.environ["DXGPT_API_KEY"] = ""
os.environ["DOCUMENT_STORAGE_PATH"] = tempfile.mkdtemp(prefix="dbbridge_test_docs_")
os.environ["REMINDERS_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import models  # noqa: F401,E402 - registers every table
from app.core.database import Base, engine  # noqa: E402
from app.core.security import clear_rate_limits  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _apply_migrations() -> Generator:
    """Create/upgrade the schema with Alembic once per test session."""
    from alembic.config import Config

    from alembic import command

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_db() -> Generator:
    """Empty database + cleared rate limits before every test."""
    tables = ", ".join(f'"{t}"' for t in sorted(Base.metadata.tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    clear_rate_limits()
    yield
    clear_rate_limits()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    """Direct session for assertions / fixture surgery."""
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
