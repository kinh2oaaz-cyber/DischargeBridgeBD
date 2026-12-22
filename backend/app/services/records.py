"""Record-level access helpers shared by the care modules.

`app.services.authz` answers "may this user see this patient at all".
This module narrows that to a single discharge record: a professional may only
touch records of their own hospital, and a caregiver only while their consent
covers the requested scope. Every failure is a 404 so the API never discloses
that another user's record exists.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import (
    ROLE_CAREGIVER,
    ROLE_PROFESSIONAL,
    ROLE_SYSTEM_ADMIN,
    DischargeRecord,
    User,
)
from app.services.authz import active_consent


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")


def get_record_or_404(db: Session, record_id: uuid.UUID) -> DischargeRecord:
    record = db.get(DischargeRecord, record_id)
    if record is None or record.deleted_at is not None:
        raise _not_found()
    return record


def can_access_record(db: Session, user: User, record: DischargeRecord, scope: str | None = None) -> bool:
    if record.deleted_at is not None:
        return False
    if user.id == record.patient_user_id:
        return True
    if user.role == ROLE_SYSTEM_ADMIN:
        return True
    if user.role == ROLE_CAREGIVER:
        return (
            active_consent(
                db,
                patient_user_id=record.patient_user_id,
                caregiver_user_id=user.id,
                scope=scope,
            )
            is not None
        )
    if user.role == ROLE_PROFESSIONAL:
        profile = user.professional_profile
        return bool(
            profile
            and profile.is_verified
            and profile.hospital_id is not None
            and record.hospital_id == profile.hospital_id
        )
    return False


def require_record_access(
    db: Session, user: User, record: DischargeRecord, scope: str | None = None
) -> None:
    if not can_access_record(db, user, record, scope):
        raise _not_found()


def resolve_patient_for_write(
    db: Session, user: User, record_id: uuid.UUID | None, scope: str
) -> uuid.UUID:
    """Return the patient a new care item belongs to.

    With a record, access to that record is enforced and its patient is used.
    Without one, only patients may create items for themselves - a caregiver
    or professional must always attach the item to a discharge record.
    """
    if record_id is not None:
        record = get_record_or_404(db, record_id)
        require_record_access(db, user, record, scope)
        return record.patient_user_id
    if user.role == "patient":
        return user.id
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Select a discharge record first",
    )
