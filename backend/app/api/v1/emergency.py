"""Emergency QR health card endpoints.

Private endpoints are patient-only. The public ``/emergency/{token}`` endpoint
is unauthenticated by design but rate-limited, access-logged and returns only
the minimal enabled fields.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import enforce_rate_limit, get_current_user, hash_token, new_refresh_token
from app.models import ROLE_PATIENT, EmergencyCard, EmergencyCardAccess, User, utcnow
from app.schemas.common import Page
from app.schemas.emergency import (
    EmergencyAccessEventOut,
    EmergencyCardOut,
    EmergencyCardPreview,
    EmergencyCardUpdate,
)
from app.services.audit import record_audit
from app.services.authz import require_staff_role
from app.services.emergency_card import card_data, card_for_token, card_for_user, patient_of_card

router = APIRouter(tags=["emergency-card"])

_PUBLIC_RATE_LIMIT = 30  # views per IP per minute


def _own_card(db: Session, user: User) -> EmergencyCard:
    card = card_for_user(db, user)
    if card is None:
        raise not_found("No emergency card exists yet")
    return card


def _event(db: Session, card: EmergencyCard, action: str, request: Request | None) -> None:
    db.add(
        EmergencyCardAccess(
            card_id=card.id,
            action=action,
            ip_address=request.client.host if request and request.client else None,
            user_agent=(request.headers.get("User-Agent") or "")[:400] if request else None,
        )
    )


@router.get("/emergency-cards/me", response_model=EmergencyCardOut)
def get_my_card(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> EmergencyCardOut:
    return EmergencyCardOut.model_validate(_own_card(db, user))


@router.put("/emergency-cards/me", response_model=EmergencyCardOut)
def save_my_card(
    payload: EmergencyCardUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyCardOut:
    """Create the card, or update it. Saving a revoked card issues a new token."""
    require_staff_role(user, ROLE_PATIENT)
    card = card_for_user(db, user)
    issued_token: str | None = None

    if card is None:
        raw, token_hash = new_refresh_token()
        card = EmergencyCard(
            patient_user_id=user.id,
            token_hash=token_hash,
            fields=payload.fields,
            instructions=payload.instructions,
            is_active=True,
        )
        db.add(card)
        db.flush()
        issued_token = raw
        action = "create"
    else:
        card.fields = payload.fields
        card.instructions = payload.instructions
        if not card.is_active:
            raw, token_hash = new_refresh_token()
            card.token_hash = token_hash
            card.is_active = True
            card.revoked_at = None
            issued_token = raw
            action = "regenerate"
        else:
            action = "update"

    _event(db, card, action, request)
    record_audit(
        db,
        action=f"emergency_card.{action}",
        user=user,
        entity_type="emergency_card",
        entity_id=card.id,
        after={"fields": payload.fields, "active": card.is_active},
        request=request,
    )
    db.commit()
    db.refresh(card)
    out = EmergencyCardOut.model_validate(card)
    out.link_token = issued_token
    return out


@router.post("/emergency-cards/me/regenerate", response_model=EmergencyCardOut)
def regenerate_my_card(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyCardOut:
    require_staff_role(user, ROLE_PATIENT)
    card = _own_card(db, user)
    raw, token_hash = new_refresh_token()
    card.token_hash = token_hash
    card.is_active = True
    card.revoked_at = None
    _event(db, card, "regenerate", request)
    record_audit(
        db, action="emergency_card.regenerate", user=user, entity_type="emergency_card",
        entity_id=card.id, request=request,
    )
    db.commit()
    db.refresh(card)
    out = EmergencyCardOut.model_validate(card)
    out.link_token = raw
    return out


@router.post("/emergency-cards/me/revoke", response_model=EmergencyCardOut)
def revoke_my_card(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmergencyCardOut:
    require_staff_role(user, ROLE_PATIENT)
    card = _own_card(db, user)
    card.is_active = False
    card.revoked_at = utcnow()
    _event(db, card, "revoke", request)
    record_audit(
        db, action="emergency_card.revoke", user=user, entity_type="emergency_card",
        entity_id=card.id, request=request,
    )
    db.commit()
    db.refresh(card)
    return EmergencyCardOut.model_validate(card)


@router.get("/emergency-cards/me/preview", response_model=EmergencyCardPreview)
def preview_my_card(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> EmergencyCardPreview:
    card = _own_card(db, user)
    return EmergencyCardPreview(**card_data(db, user, card))


@router.get("/emergency-cards/me/access-log", response_model=Page[EmergencyAccessEventOut])
def my_card_access_log(
    page: int = 1,
    page_size: int = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[EmergencyAccessEventOut]:
    from sqlalchemy import func

    card = _own_card(db, user)
    stmt = select(EmergencyCardAccess).where(EmergencyCardAccess.card_id == card.id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(EmergencyCardAccess.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[EmergencyAccessEventOut](
        items=[EmergencyAccessEventOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/emergency/{token}", response_model=EmergencyCardPreview)
def view_emergency_card(
    token: str, request: Request, db: Session = Depends(get_db)
) -> EmergencyCardPreview:
    """Public read-only view. Only a valid, active token resolves."""
    ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"emergency_view:{ip}", _PUBLIC_RATE_LIMIT)

    card = card_for_token(db, hash_token(token))
    if card is None or not card.is_active:
        raise not_found("This emergency card is not available")

    patient = patient_of_card(db, card)
    if patient is None or not patient.is_active:
        raise not_found("This emergency card is not available")

    card.last_accessed_at = utcnow()
    card.access_count = (card.access_count or 0) + 1
    _event(db, card, "view", request)
    db.commit()

    return EmergencyCardPreview(**card_data(db, patient, card))
