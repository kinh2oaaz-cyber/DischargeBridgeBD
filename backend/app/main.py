"""DischargeBridge BD - FastAPI application.

From Hospital to Home, Safely.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.security import enforce_rate_limit

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(
    title="DischargeBridge BD API",
    version="1.0.0",
    description=(
        "DischargeBridge BD - understand and follow hospital discharge "
        "instructions at home. Educational support only; never a substitute "
        "for professional medical care."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# --- CORS (explicit allow-list; credentials enabled for the refresh cookie) ---
allowed_origins = settings.allowed_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def general_rate_limit(request: Request, call_next):
    """Per-IP request limit for the API (documented in docs/API.md §14)."""
    if request.url.path.startswith(settings.API_PREFIX) and settings.API_RATE_LIMIT_PER_MINUTE > 0:
        client_ip = request.client.host if request.client else "unknown"
        try:
            enforce_rate_limit(f"api:{client_ip}", settings.API_RATE_LIMIT_PER_MINUTE)
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail, "code": "rate_limited"},
                headers={"Retry-After": "60"},
            )
    return await call_next(request)


@app.middleware("http")
async def request_context_and_security_headers(request: Request, call_next):
    """Attach a request id, then standard hardening headers on every response."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    try:
        response = await call_next(request)
    except Exception:
        # Let the centralized handler produce the 500 envelope.
        raise
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    if settings.APP_ENV == "production":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


register_exception_handlers(app)

app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/", include_in_schema=False)
async def root() -> JSONResponse:
    return JSONResponse(
        {
            "service": "dischargebridge-bd-api",
            "tagline": "From Hospital to Home, Safely.",
            "docs": "/docs",
            "health": f"{settings.API_PREFIX}/health",
        }
    )


@app.get("/health", include_in_schema=False)
async def root_health() -> JSONResponse:
    """Convenience liveness alias for probes that expect /health."""
    return JSONResponse({"status": "ok", "service": "dischargebridge-bd-api"})


def create_app() -> FastAPI:
    """Factory for test tooling / ASGI servers that prefer a factory."""
    return app
