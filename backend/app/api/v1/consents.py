"""Caregiver consent endpoints (Module H).

A patient invites a caregiver by email; the caregiver accepts or declines;
the patient can revoke at any time. Access rules read the consent live, so a
revocation takes effect on the next request.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request, conflict, not_found
from app.core.security import get_current_user
from app.models import (
    ROLE_CAREGIVER,
    ROLE_PATIENT,
    ROLE_SYSTEM_ADMIN,
    AuditLog,
    PatientConsent,
    User,
    utcnow,
)
from app.schemas.account import (
    AccessLogEntry,
    AccessLogPage,
    ConsentCreate,
    ConsentOut,
    ConsentPerson,
)
from app.services.audit import record_audit
from app.services.authz import active_consent, require_staff_role

router = APIRouter(prefix="/consents", tags=["consents"])


def _consent_out(db: Session, consent: PatientConsent) -> ConsentOut:
    people = {
        user.id: user
        for user in db.execute(
            select(User).where(User.id.in_([consent.patient_user_id, consent.caregiver_user_id]))
        )
        .scalars()
        .all()
    }
    patient = people.get(consent.patient_user_id)
    caregiver = people.get(consent.caregiver_user_id)

    def person(user: User | None, user_id: uuid.UUID) -> ConsentPerson:
        return ConsentPerson(id=user_id, full_name=user.full_name if user else "Unknown user")

    return ConsentOut(
        id=consent.id,
        patient=person(patient, consent.patient_user_id),
        caregiver=person(caregiver, consent.caregiver_user_id),
        scopes=list(consent.scopes or []),
        status=consent.status,
        note=consent.note,
        granted_at=consent.granted_at,
        revoked_at=consent.revoked_at,
        created_at=consent.created_at,
    )


@router.post("", response_model=ConsentOut, status_code=status.HTTP_201_CREATED)
def create_consent(
    payload: ConsentCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentOut:
    require_staff_role(user, ROLE_PATIENT)

    caregiver = db.execute(
        select(User).where(User.email == payload.caregiver_email)
    ).scalar_one_or_none()
    if caregiver is None or caregiver.deleted_at is not None:
        raise not_found("No DischargeBridge account exists for that email")
    if caregiver.id == user.id:
        raise bad_request("You cannot invite yourself as a caregiver")
    if caregiver.role != ROLE_CAREGIVER:
        raise bad_request(
            "That account is not a caregiver account. Ask them to sign up as a caregiver.",
            code="not_a_caregiver",
        )

    existing = db.execute(
        select(PatientConsent).where(
            PatientConsent.patient_user_id == user.id,
            PatientConsent.caregiver_user_id == caregiver.id,
        )
    ).scalar_one_or_none()

    if existing is not None and existing.status in ("pending", "active"):
        raise conflict(
            "You already have an invitation or active consent with this caregiver",
            code="consent_exists",
        )

    if existing is not None:
        # A revoked consent can be renewed: reset the row (the pair is unique).
        existing.status = "pending"
        existing.scopes = payload.scopes
        existing.note = payload.note
        existing.granted_at = None
        existing.granted_by = None
        existing.revoked_at = None
        existing.revoked_by = None
        existing.updated_at = utcnow()
        consent = existing
    else:
        consent = PatientConsent(
            patient_user_id=user.id,
            caregiver_user_id=caregiver.id,
            scopes=payload.scopes,
            note=payload.note,
            status="pending",
        )
        db.add(consent)
    db.flush()

    record_audit(
        db,
        action="consent.create",
        user=user,
        entity_type="consent",
        entity_id=consent.id,
        after={"scopes": consent.scopes, "status": consent.status},
        request=request,
    )
    db.commit()
    db.refresh(consent)
    return _consent_out(db, consent)


@router.get("", response_model=list[ConsentOut])
def list_consents(
    direction: str = Query("outgoing", pattern="^(outgoing|incoming)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConsentOut]:
    stmt = select(PatientConsent).order_by(PatientConsent.created_at.desc())
    if direction == "incoming":
        stmt = stmt.where(PatientConsent.caregiver_user_id == user.id)
    else:
        stmt = stmt.where(PatientConsent.patient_user_id == user.id)
    consents = db.execute(stmt).scalars().all()
    return [_consent_out(db, consent) for consent in consents]


def _own_consent(db: Session, consent_id: uuid.UUID) -> PatientConsent:
    consent = db.get(PatientConsent, consent_id)
    if consent is None:
        raise not_found("Consent not found")
    return consent


@router.post("/{consent_id}/accept", response_model=ConsentOut)
def accept_consent(
    consent_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentOut:
    consent = _own_consent(db, consent_id)
    if consent.caregiver_user_id != user.id:
        raise not_found("Consent not found")
    if consent.status != "pending":
        raise conflict("This invitation is no longer pending", code="invalid_consent_state")

    consent.status = "active"
    consent.granted_at = utcnow()
    consent.granted_by = consent.patient_user_id
    record_audit(
        db,
        action="consent.accept",
        user=user,
        entity_type="consent",
        entity_id=consent.id,
        after={"status": consent.status},
        request=request,
    )
    db.commit()
    db.refresh(consent)
    return _consent_out(db, consent)


@router.post("/{consent_id}/decline", response_model=ConsentOut)
def decline_consent(
    consent_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentOut:
    consent = _own_consent(db, consent_id)
    if consent.caregiver_user_id != user.id:
        raise not_found("Consent not found")
    if consent.status != "pending":
        raise conflict("This invitation is no longer pending", code="invalid_consent_state")

    consent.status = "revoked"
    consent.revoked_at = utcnow()
    consent.revoked_by = user.id
    record_audit(
        db,
        action="consent.decline",
        user=user,
        entity_type="consent",
        entity_id=consent.id,
        after={"status": consent.status},
        request=request,
    )
    db.commit()
    db.refresh(consent)
    return _consent_out(db, consent)


@router.post("/{consent_id}/revoke", response_model=ConsentOut)
def revoke_consent(
    consent_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentOut:
    consent = _own_consent(db, consent_id)
    if consent.patient_user_id != user.id and user.role != ROLE_SYSTEM_ADMIN:
        raise not_found("Consent not found")
    if consent.status == "revoked":
        raise conflict("This consent is already revoked", code="invalid_consent_state")

    consent.status = "revoked"
    consent.revoked_at = utcnow()
    consent.revoked_by = user.id
    record_audit(
        db,
        action="consent.revoke",
        user=user,
        entity_type="consent",
        entity_id=consent.id,
        after={"status": consent.status},
        request=request,
    )
    db.commit()
    db.refresh(consent)
    return _consent_out(db, consent)


@router.get("/{patient_id}/access-log", response_model=AccessLogPage)
def consent_access_log(
    patient_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessLogPage:
    """Who has accessed this patient's data (visible to the patient,
    their consented caregivers and system admins)."""
    allowed = (
        user.id == patient_id
        or user.role == ROLE_SYSTEM_ADMIN
        or (
            user.role == ROLE_CAREGIVER
            and active_consent(db, patient_user_id=patient_id, caregiver_user_id=user.id)
            is not None
        )
    )
    if not allowed:
        raise not_found("Patient not found")

    base = select(AuditLog).where(
        AuditLog.action == "access.patient_data",
        AuditLog.entity_id == str(patient_id),
    )
    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = (
        db.execute(
            base.order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    actor_ids = {row.actor_user_id for row in rows if row.actor_user_id}
    actors = {
        actor.id: actor
        for actor in db.execute(select(User).where(User.id.in_(actor_ids))).scalars()
    } if actor_ids else {}

    items = []
    for row in rows:
        actor = actors.get(row.actor_user_id) if row.actor_user_id else None
        resource = row.after.get("resource") if isinstance(row.after, dict) else None
        items.append(
            AccessLogEntry(
                id=row.id,
                action=row.action,
                actor=(
                    {
                        "id": actor.id,
                        "full_name": actor.full_name,
                        "role": actor.role,
                    }
                    if actor
                    else None
                ),
                resource=resource,
                ip_address=row.ip_address,
                created_at=row.created_at,
            )
        )
    return AccessLogPage(items=items, total=total, page=page, page_size=page_size)
