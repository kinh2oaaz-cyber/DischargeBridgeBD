"""Server-side authorization rules.

Central place for "who may touch this patient's data":

* the patient themself,
* a caregiver holding an **active** consent that includes the scope,
* a verified professional whose hospital handled the patient's discharge,
* a system administrator (always audited).

Everyone else gets 404 (not 403) for patient-scoped resources so the API never
discloses whether another user's record exists.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ROLE_CAREGIVER,
    ROLE_PATIENT,
    ROLE_PROFESSIONAL,
    ROLE_SYSTEM_ADMIN,
    DischargeRecord,
    PatientConsent,
    User,
)

SCOPE_DISCHARGES = "discharges"
SCOPE_MEDICATIONS = "medications"
SCOPE_FOLLOWUPS = "followups"
SCOPE_TASKS = "tasks"
SCOPE_GUIDES = "guides"


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")


def active_consent(db: Session, *, patient_user_id: uuid.UUID, caregiver_user_id: uuid.UUID,
                   scope: str | None = None) -> PatientConsent | None:
    """Return the active consent granting `scope`, or None."""
    consent = db.execute(
        select(PatientConsent).where(
            PatientConsent.patient_user_id == patient_user_id,
            PatientConsent.caregiver_user_id == caregiver_user_id,
            PatientConsent.status == "active",
        )
    ).scalar_one_or_none()
    if consent is None:
        return None
    if scope is not None:
        scopes = consent.scopes or []
        if scope not in scopes:
            return None
    return consent


def professional_can_access_patient(db: Session, user: User, patient_user_id: uuid.UUID) -> bool:
    """A professional may read a patient's data only when the patient has a
    discharge record at the professional's own hospital."""
    if user.role != ROLE_PROFESSIONAL:
        return False
    profile = user.professional_profile
    if profile is None or not profile.is_verified or profile.hospital_id is None:
        return False
    row = db.execute(
        select(DischargeRecord.id)
        .where(
            DischargeRecord.patient_user_id == patient_user_id,
            DischargeRecord.hospital_id == profile.hospital_id,
            DischargeRecord.deleted_at.is_(None),
        )
        .limit(1)
    ).first()
    return row is not None


def can_access_patient(db: Session, user: User, patient_user_id: uuid.UUID,
                       scope: str | None = None) -> bool:
    if user.id == patient_user_id:
        return True
    if user.role == ROLE_SYSTEM_ADMIN:
        return True
    if user.role == ROLE_CAREGIVER:
        return active_consent(db, patient_user_id=patient_user_id,
                              caregiver_user_id=user.id, scope=scope) is not None
    if user.role == ROLE_PROFESSIONAL:
        return professional_can_access_patient(db, user, patient_user_id)
    # hospital_admin: no automatic access to identifiable clinical records.
    return False


def require_patient_access(db: Session, user: User, patient_user_id: uuid.UUID,
                           scope: str | None = None) -> None:
    """Raise 404 when `user` may not access `patient_user_id`'s data."""
    if not can_access_patient(db, user, patient_user_id, scope=scope):
        raise _not_found()


def accessible_patient_ids(db: Session, user: User, scope: str | None = None) -> set[uuid.UUID] | None:
    """Every patient whose data `user` may read for `scope`.

    Returns ``None`` for unrestricted access (system administrator), so callers
    can skip the filter entirely.
    """
    if user.role == ROLE_SYSTEM_ADMIN:
        return None
    if user.role == ROLE_PATIENT:
        return {user.id}
    if user.role == ROLE_CAREGIVER:
        consents = db.execute(
            select(PatientConsent).where(
                PatientConsent.caregiver_user_id == user.id,
                PatientConsent.status == "active",
            )
        ).scalars()
        ids = set()
        for consent in consents:
            if scope is None or scope in (consent.scopes or []):
                ids.add(consent.patient_user_id)
        return ids
    if user.role == ROLE_PROFESSIONAL:
        profile = user.professional_profile
        if profile is None or not profile.is_verified or profile.hospital_id is None:
            return set()
        rows = db.execute(
            select(DischargeRecord.patient_user_id).where(
                DischargeRecord.hospital_id == profile.hospital_id,
                DischargeRecord.deleted_at.is_(None),
            )
        ).scalars().all()
        return set(rows)
    return set()


def require_staff_role(user: User, *roles: str) -> None:
    """Raise 403 when the user's role is not in `roles`."""
    if user.role not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action",
        )


def require_system_admin(user: User) -> None:
    require_staff_role(user, ROLE_SYSTEM_ADMIN)


def require_professional(user: User) -> None:
    """Raise 403 unless the user is a verified healthcare professional."""
    if user.role != ROLE_PROFESSIONAL:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action",
        )
    profile = user.professional_profile
    if profile is None or not profile.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your professional account is not verified yet",
        )
