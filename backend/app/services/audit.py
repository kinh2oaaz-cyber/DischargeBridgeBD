"""Audit logging helper.

Every sensitive action (authentication, consent changes, record access by a
professional, clinical corrections, administrative changes) is written to
`audit_logs`. Payloads are deliberately small: no passwords, tokens or full
document contents.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User

# Fields that must never be persisted in an audit payload.
_FORBIDDEN_KEYS = {
    "password", "new_password", "old_password", "password_hash", "hashed_password",
    "token", "access_token", "refresh_token", "secret", "secret_key", "api_key",
    "authorization", "cookie",
}


def _scrub(payload: Any, depth: int = 0) -> Any:
    if depth > 6:
        return None
    if isinstance(payload, dict):
        return {
            str(k): (_scrub(v, depth + 1) if str(k).lower() not in _FORBIDDEN_KEYS else "[redacted]")
            for k, v in payload.items()
        }
    if isinstance(payload, (list, tuple)):
        return [_scrub(v, depth + 1) for v in payload]
    if isinstance(payload, uuid.UUID):
        return str(payload)
    if isinstance(payload, (str, int, float, bool)) or payload is None:
        return payload
    return str(payload)


def client_ip(request: Request | None) -> str | None:
    if request is None or request.client is None:
        return None
    return request.client.host


def record_patient_access(
    db: Session,
    *,
    user: User,
    patient_user_id,
    resource: str,
    request: Request | None = None,
) -> None:
    """Audit that a non-owner (caregiver/professional/admin) read patient data.

    Every module must call this when access is granted through a consent or a
    professional scope, so `GET /consents/{patient_id}/access-log` can show
    patients exactly who has seen their information.
    """
    record_audit(
        db,
        action="access.patient_data",
        user=user,
        entity_type="patient",
        entity_id=patient_user_id,
        after={"resource": resource},
        request=request,
    )


def record_audit(
    db: Session,
    *,
    action: str,
    user: User | None = None,
    entity_type: str | None = None,
    entity_id: Any = None,
    before: Any = None,
    after: Any = None,
    outcome: str = "success",
    request: Request | None = None,
    commit: bool = False,
) -> AuditLog:
    """Persist an audit entry. Never raises — auditing must not break requests."""
    try:
        entry = AuditLog(
            actor_user_id=user.id if user else None,
            actor_role=user.role if user else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            before=_scrub(before),
            after=_scrub(after),
            outcome=outcome,
            ip_address=client_ip(request),
            user_agent=(request.headers.get("User-Agent")[:400] if request and request.headers.get("User-Agent") else None),
            request_id=(request.headers.get("X-Request-ID") if request else None),
        )
        db.add(entry)
        if commit:
            db.commit()
        else:
            db.flush()
        return entry
    except Exception as exc:  # pragma: no cover - audit must never break the request
        import logging

        logging.getLogger("dischargebridge.audit").warning(
            "Failed to persist audit entry for action=%s: %s", action, type(exc).__name__
        )
        try:
            db.rollback()
        except Exception:
            pass
        return None  # type: ignore[return-value]
