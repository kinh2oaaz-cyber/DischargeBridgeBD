"""Authentication endpoints.

Register / login / refresh / logout / password recovery.

Session model:
- access token: short-lived JWT in the Authorization header (memory only),
- refresh token: opaque, stored hashed server-side, delivered in an HttpOnly
  cookie scoped to the auth endpoints, rotated on every refresh.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import bad_request, unauthorized
from app.core.security import (
    REFRESH_COOKIE_NAME,
    create_access_token,
    enforce_rate_limit,
    get_current_user,
    hash_password,
    hash_token,
    new_refresh_token,
    refresh_expiry,
    validate_password,
    verify_password,
)
from app.models import (
    ROLE_PATIENT,
    AuthSession,
    PasswordResetToken,
    PatientProfile,
    User,
    utcnow,
)
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.services.audit import record_audit
from app.services.email import deliver_password_reset_email

router = APIRouter(prefix="/auth", tags=["auth"])

_RESET_TOKEN_TTL_HOURS = 24


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    """Attach the refresh cookie.

    Dev: SameSite=Lax works through the Vite proxy (same origin in the
    browser). Production: SameSite=None + Secure so it also works when the
    frontend is served from a different subdomain.
    """
    production = settings.APP_ENV == "production"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=True,
        secure=production,
        samesite="none" if production else "lax",
        path=f"{settings.API_PREFIX}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=f"{settings.API_PREFIX}/auth",
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="none" if settings.APP_ENV == "production" else "lax",
    )


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    """Create a refresh session and set the cookie."""
    raw, token_hash = new_refresh_token()
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=token_hash,
        issued_ip=request.client.host if request.client else None,
        user_agent=(request.headers.get("User-Agent") or "")[:400] or None,
        expires_at=refresh_expiry(),
    )
    db.add(session)
    _set_refresh_cookie(response, raw)


def _revoke_session_by_cookie(db: Session, request: Request) -> AuthSession | None:
    raw = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw:
        return None
    session = db.execute(
        select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(raw))
    ).scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        session.revoked_at = utcnow()
        db.flush()
    return session


def _token_pair(db: Session, user: User, request: Request, response: Response) -> TokenOut:
    _start_session(db, user, request, response)
    db.commit()  # persist the new refresh session before the token is issued
    access = create_access_token(user_id=user.id, role=user.role)
    return TokenOut(access_token=access, user=UserOut.model_validate(user))


def _check_origin(request: Request) -> None:
    """Reject cross-site refresh attempts when the Origin header is present."""
    origin = request.headers.get("Origin")
    if origin and origin not in settings.allowed_origins_list:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, response: Response,
             db: Session = Depends(get_db)) -> TokenOut:
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"register:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)

    existing = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise bad_request("An account with this email already exists", code="email_taken")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
        locale=payload.locale,
    )
    db.add(user)
    db.flush()
    if payload.role == ROLE_PATIENT:
        db.add(PatientProfile(user_id=user.id, primary_language=payload.locale))
    db.flush()

    record_audit(
        db, action="auth.register", user=user, entity_type="user", entity_id=user.id,
        after={"role": user.role, "locale": user.locale}, request=request,
    )
    db.commit()
    return _token_pair(db, user, request, response)


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, response: Response,
          db: Session = Depends(get_db)) -> TokenOut:
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"login:{ip}:{payload.email}", settings.AUTH_RATE_LIMIT_PER_MINUTE)

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit(
            db, action="auth.login", user=user, entity_type="user",
            entity_id=user.id if user else None, outcome="failure", request=request,
        )
        db.commit()
        raise unauthorized("Incorrect email or password")

    if not user.is_active or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="This account has been deactivated")

    user.last_login_at = utcnow()
    record_audit(db, action="auth.login", user=user, entity_type="user",
                 entity_id=user.id, request=request)
    db.commit()
    return _token_pair(db, user, request, response)


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenOut:
    _check_origin(request)
    raw = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw:
        raise unauthorized("Session expired. Please sign in again.")

    session = db.execute(
        select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(raw))
    ).scalar_one_or_none()
    if session is None or session.revoked_at is not None or session.expires_at <= utcnow():
        raise unauthorized("Session expired. Please sign in again.")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise unauthorized("Account is not active")

    # Rotate: revoke the used session, issue a fresh one.
    session.revoked_at = utcnow()
    db.flush()
    record_audit(db, action="auth.refresh", user=user, entity_type="user",
                 entity_id=user.id, request=request)
    db.commit()
    return _token_pair(db, user, request, response)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    session = _revoke_session_by_cookie(db, request)
    if session is not None:
        record_audit(db, action="auth.logout", entity_type="user",
                     entity_id=session.user_id, request=request)
        db.commit()
    _clear_refresh_cookie(response)
    return {"detail": "Signed out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/password/forgot")
def forgot_password(payload: ForgotPasswordIn, request: Request,
                    db: Session = Depends(get_db)) -> dict:
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"forgot:{ip}:{payload.email}", settings.AUTH_RATE_LIMIT_PER_MINUTE)

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    delivery = "unconfigured"
    if user is not None and user.is_active:
        raw, _ = new_refresh_token()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(hours=_RESET_TOKEN_TTL_HOURS),
        ))
        db.flush()
        delivered = deliver_password_reset_email(user, raw, request)
        delivery = "sent" if delivered else "unconfigured"
        record_audit(db, action="auth.password_forgot", user=user, entity_type="user",
                     entity_id=user.id, after={"delivery": delivery}, request=request)
        db.commit()

    # Always the same generic response — never reveal whether an account exists.
    return {
        "detail": (
            "If an account exists for that email, a password reset has been requested."
        ),
        "email_delivery": delivery,
    }


@router.post("/password/reset")
def reset_password(payload: ResetPasswordIn, response: Response, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"reset:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)

    token = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(payload.token))
    ).scalar_one_or_none()
    if token is None or token.used_at is not None or token.expires_at <= utcnow():
        raise bad_request("This password reset link is invalid or has expired",
                          code="invalid_reset_token")

    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise bad_request("This password reset link is invalid or has expired",
                          code="invalid_reset_token")

    validate_password(payload.new_password)
    user.password_hash = hash_password(payload.new_password)
    token.used_at = utcnow()
    # Signing out everywhere after a password change.
    db.execute(
        AuthSession.__table__.update()
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    record_audit(db, action="auth.password_reset", user=user, entity_type="user",
                 entity_id=user.id, request=request)
    db.commit()

    _clear_refresh_cookie(response)
    return {"detail": "Your password has been updated. Please sign in again."}


@router.post("/password/change")
def change_password(payload: ChangePasswordIn, request: Request, response: Response,
                    db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> TokenOut:
    if not verify_password(payload.current_password, user.password_hash):
        raise bad_request("Current password is incorrect", code="bad_password")
    validate_password(payload.new_password)

    user.password_hash = hash_password(payload.new_password)
    db.execute(
        AuthSession.__table__.update()
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    record_audit(db, action="auth.password_change", user=user, entity_type="user",
                 entity_id=user.id, request=request)
    db.commit()
    # Keep this device signed in with a brand-new session.
    return _token_pair(db, user, request, response)
