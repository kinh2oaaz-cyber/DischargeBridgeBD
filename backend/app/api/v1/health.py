"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness probe — no dependencies, always fast."""
    return {
        "status": "ok",
        "service": "dischargebridge-bd-api",
        "version": "1.0.0",
        "environment": settings.APP_ENV,
    }


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)) -> dict:
    """Readiness probe — verifies database connectivity and reports
    (never exposes) whether the AI provider is configured."""
    db.execute(text("SELECT 1"))
    return {
        "status": "ready",
        "database": "connected",
        "ai_provider_configured": settings.ai_configured,
        "gemini_configured": settings.gemini_configured,
        "storage_path": settings.DOCUMENT_STORAGE_PATH,
    }
