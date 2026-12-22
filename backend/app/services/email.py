"""Optional email delivery (independently configurable).

Email is never assumed: `deliver_password_reset_email` returns True only when
an SMTP provider is configured **and** the server accepted the message. When
unconfigured, callers report delivery as `unconfigured` and never claim an
email was sent.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urljoin

from fastapi import Request

from app.core.config import settings

logger = logging.getLogger("dischargebridge.email")

_FRONTEND_ORIGIN_CANDIDATES = settings.allowed_origins_list


def _frontend_origin(request: Request | None = None) -> str:
    if request is not None:
        origin = request.headers.get("Origin") or request.headers.get("Referer")
        if origin:
            # Referer may include a path; keep scheme://host[:port].
            if "://" in origin:
                parts = origin.split("://", 1)[1]
                return f"{origin.split('://', 1)[0]}://{parts.split('/')[0]}"
    if _FRONTEND_ORIGIN_CANDIDATES:
        return _FRONTEND_ORIGIN_CANDIDATES[0]
    return "http://localhost:5173"


def build_reset_link(raw_token: str, request: Request | None = None) -> str:
    base = _frontend_origin(request)
    return urljoin(base.rstrip("/") + "/", f"reset-password?token={raw_token}")


def deliver_password_reset_email(user, raw_token: str, request: Request | None = None) -> bool:
    """Send a password reset email. Returns True only if SMTP accepted it."""
    if not settings.SMTP_HOST:
        return False
    link = build_reset_link(raw_token, request)
    message = EmailMessage()
    message["Subject"] = "DischargeBridge BD — password reset"
    message["From"] = settings.NOTIFICATION_EMAIL_FROM or settings.SMTP_USER
    message["To"] = user.email
    message.set_content(
        f"Hello {user.full_name},\n\n"
        "Use the link below to set a new password for your DischargeBridge BD account.\n"
        f"{link}\n\n"
        f"This link expires in 24 hours. If you did not request it, ignore this email.\n\n"
        "— DischargeBridge BD\nFrom Hospital to Home, Safely.\n"
    )
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            try:
                server.starttls()
                server.ehlo()
            except smtplib.SMTPNotSupportedError:
                pass  # plaintext SMTP (only acceptable behind a trusted relay)
            if settings.SMTP_USER:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)
        return True
    except Exception as exc:  # noqa: BLE001 - delivery failures must not leak
        logger.warning("Password reset email failed: %s", type(exc).__name__)
        return False
