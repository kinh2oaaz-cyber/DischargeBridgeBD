"""Authentication and authorization primitives.

Design:
- Access tokens are short-lived HS256 JWTs carried in the ``Authorization``
  header (Bearer). The frontend keeps them in memory only.
- Refresh tokens are opaque random strings stored **only as SHA-256 hashes**
  in the ``auth_sessions`` table and delivered in an HttpOnly, SameSite=Strict
  cookie, so they are neither readable by JS nor sent cross-site (no CSRF).
- Roles are enforced server-side by dependency factories; row ownership is
  enforced in every query. Cross-user reads return 404 to avoid disclosing
  existence of another user's records.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db

ALGORITHM = "HS256"
REFRESH_COOKIE_NAME = "dbbridge_refresh"

# bcrypt silently truncates at 72 bytes; reject longer passwords outright.
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 72


# --------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):  # malformed hash stored
        return False


def validate_password(password: str) -> None:
    """Raise HTTP 422 if the password does not meet policy."""
    if len(password) < PASSWORD_MIN_LENGTH or len(password) > PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters long.",
        )


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(*, user_id: uuid.UUID, role: str, expires_minutes: int | None = None) -> str:
    lifetime = timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    now = _now()
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate an access token. Raises JWTError on failure."""
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    if payload.get("type") != "access":
        raise JWTError("Wrong token type")
    return payload


def new_refresh_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash). The raw value is never stored."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def refresh_expiry() -> datetime:
    return _now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


# --------------------------------------------------------------------------
# Current-user dependencies
# --------------------------------------------------------------------------
def _extract_bearer(request: Request) -> str | None:
    header = request.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        token = header[7:].strip()
        return token or None
    return None


def get_current_user(
    request: Request, db: Session = Depends(get_db)
):
    """Return the authenticated active user or raise 401."""
    from app.models import User

    token = _extract_bearer(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is not active",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_current_user(request: Request, db: Session = Depends(get_db)):
    """Return the authenticated user or None (never raises)."""
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


def require_roles(*roles: str) -> Callable:
    """Dependency factory restricting an endpoint to specific roles."""

    def _dependency(user=Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return user

    return _dependency


def require_verified_professional(user) -> None:
    """Professionals must have a verified profile to review clinical content."""
    from app.models import ROLE_PROFESSIONAL

    if user.role != ROLE_PROFESSIONAL:
        return
    profile = user.professional_profile
    if profile is None or not profile.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your professional account is not verified yet",
        )


# --------------------------------------------------------------------------
# Rate limiting (in-process, per key; good enough for a single instance)
# --------------------------------------------------------------------------
_rate_buckets: dict[str, list[datetime]] = {}


def enforce_rate_limit(key: str, limit_per_minute: int) -> None:
    """Raise 429 when `key` exceeds `limit_per_minute` within 60 seconds."""
    now = _now()
    window_start = now - timedelta(minutes=1)
    bucket = [t for t in _rate_buckets.get(key, []) if t > window_start]
    if len(bucket) >= limit_per_minute:
        _rate_buckets[key] = bucket
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please wait a minute and try again.",
        )
    bucket.append(now)
    _rate_buckets[key] = bucket


def clear_rate_limits() -> None:
    """Test helper — reset all in-memory rate limit buckets."""
    _rate_buckets.clear()
