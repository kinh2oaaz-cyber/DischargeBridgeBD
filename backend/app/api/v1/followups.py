"""Follow-up appointment endpoints (Module E).

Appointment dates always come from a human (document or entry) - the system
never invents a date. Rescheduling keeps history: the old row is marked
`rescheduled` and the new row points back at it.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request, conflict, not_found
from app.core.security import get_current_user
from app.models import FollowUpAppointment, User, utcnow
from app.schemas.care import (
    FollowUpCreate,
    FollowUpOut,
    FollowUpRescheduleIn,
    FollowUpStatusIn,
    FollowUpUpdate,
)
from app.schemas.common import Page
from app.services.audit import record_audit, record_patient_access
from app.services.authz import accessible_patient_ids, require_patient_access
from app.services.records import resolve_patient_for_write

router = APIRouter(prefix="/followups", tags=["followups"])

# Allowed status transitions (documented in docs/API.md).
_TRANSITIONS: dict[str, set[str]] = {
    "scheduled": {"completed", "missed", "cancelled"},
    "rescheduled": {"completed", "missed", "cancelled"},
    "completed": {"scheduled"},
    "missed": {"scheduled"},
    "cancelled": {"scheduled"},
}


def _get_followup(db: Session, user: User, followup_id: uuid.UUID) -> FollowUpAppointment:
    appointment = db.get(FollowUpAppointment, followup_id)
    if appointment is None or appointment.deleted_at is not None:
        raise not_found("Follow-up not found")
    require_patient_access(db, user, appointment.patient_user_id, scope="followups")
    return appointment


@router.get("", response_model=Page[FollowUpOut])
def list_followups(
    status_filter: str | None = Query(default=None, alias="status"),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[FollowUpOut]:
    stmt = select(FollowUpAppointment).where(FollowUpAppointment.deleted_at.is_(None))
    if patient_id is not None:
        require_patient_access(db, user, patient_id, scope="followups")
        stmt = stmt.where(FollowUpAppointment.patient_user_id == patient_id)
    else:
        ids = accessible_patient_ids(db, user, scope="followups")
        if ids is not None:
            stmt = stmt.where(FollowUpAppointment.patient_user_id.in_(ids))
    if status_filter:
        stmt = stmt.where(FollowUpAppointment.status == status_filter)
    if from_date:
        stmt = stmt.where(FollowUpAppointment.scheduled_date >= from_date)
    if to_date:
        stmt = stmt.where(FollowUpAppointment.scheduled_date <= to_date)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(FollowUpAppointment.scheduled_date.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[FollowUpOut](
        items=[FollowUpOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=FollowUpOut, status_code=status.HTTP_201_CREATED)
def create_followup(
    payload: FollowUpCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpOut:
    patient_id = resolve_patient_for_write(db, user, payload.discharge_record_id, "followups")
    appointment = FollowUpAppointment(
        discharge_record_id=payload.discharge_record_id,
        patient_user_id=patient_id,
        scheduled_date=payload.scheduled_date,
        scheduled_time=payload.scheduled_time,
        hospital_name=payload.hospital_name,
        doctor_name=payload.doctor_name,
        purpose=payload.purpose,
        investigations=[item.model_dump() for item in payload.investigations],
        notes=payload.notes,
        created_by=user.id,
    )
    db.add(appointment)
    db.flush()
    record_audit(
        db,
        action="followup.create",
        user=user,
        entity_type="follow_up",
        entity_id=appointment.id,
        after={"scheduled_date": str(appointment.scheduled_date), "patient_user_id": str(patient_id)},
        request=request,
    )
    db.commit()
    db.refresh(appointment)
    return FollowUpOut.model_validate(appointment)


@router.get("/{followup_id}", response_model=FollowUpOut)
def get_followup(
    followup_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpOut:
    appointment = _get_followup(db, user, followup_id)
    if appointment.patient_user_id != user.id:
        record_patient_access(db, user=user, patient_user_id=appointment.patient_user_id, resource="followup")
        db.commit()
    return FollowUpOut.model_validate(appointment)


@router.patch("/{followup_id}", response_model=FollowUpOut)
def update_followup(
    followup_id: uuid.UUID,
    payload: FollowUpUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpOut:
    appointment = _get_followup(db, user, followup_id)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    if "investigations" in data and data["investigations"] is not None:
        data["investigations"] = [
            item.model_dump() if hasattr(item, "model_dump") else item for item in payload.investigations or []
        ]
    before = {key: str(getattr(appointment, key)) for key in data}
    for key, value in data.items():
        setattr(appointment, key, value)
    record_audit(
        db,
        action="followup.update",
        user=user,
        entity_type="follow_up",
        entity_id=appointment.id,
        before=before,
        after={key: str(value) for key, value in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(appointment)
    return FollowUpOut.model_validate(appointment)


@router.post("/{followup_id}/status", response_model=FollowUpOut)
def set_followup_status(
    followup_id: uuid.UUID,
    payload: FollowUpStatusIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpOut:
    appointment = _get_followup(db, user, followup_id)
    allowed = _TRANSITIONS.get(appointment.status, set())
    if payload.status not in allowed:
        raise conflict(
            f"Cannot change a '{appointment.status}' follow-up to '{payload.status}'",
            code="invalid_status_transition",
        )
    previous = appointment.status
    appointment.status = payload.status
    if payload.status == "completed":
        appointment.completed_at = utcnow()
    elif payload.status == "scheduled":
        appointment.completed_at = None
    if payload.notes:
        appointment.notes = payload.notes
    record_audit(
        db,
        action="followup.status",
        user=user,
        entity_type="follow_up",
        entity_id=appointment.id,
        before={"status": previous},
        after={"status": appointment.status},
        request=request,
    )
    db.commit()
    db.refresh(appointment)
    return FollowUpOut.model_validate(appointment)


@router.post("/{followup_id}/reschedule", response_model=FollowUpOut, status_code=status.HTTP_201_CREATED)
def reschedule_followup(
    followup_id: uuid.UUID,
    payload: FollowUpRescheduleIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpOut:
    appointment = _get_followup(db, user, followup_id)
    if appointment.status not in ("scheduled", "missed"):
        raise conflict(
            "Only a scheduled or missed follow-up can be rescheduled",
            code="invalid_status_transition",
        )

    replacement = FollowUpAppointment(
        discharge_record_id=appointment.discharge_record_id,
        patient_user_id=appointment.patient_user_id,
        hospital_id=appointment.hospital_id,
        hospital_name=appointment.hospital_name,
        doctor_name=appointment.doctor_name,
        purpose=appointment.purpose,
        scheduled_date=payload.scheduled_date,
        scheduled_time=payload.scheduled_time or appointment.scheduled_time,
        investigations=appointment.investigations,
        notes=appointment.notes,
        rescheduled_from_id=appointment.id,
        reschedule_reason=payload.reason,
        created_by=user.id,
    )
    appointment.status = "rescheduled"
    db.add(replacement)
    db.flush()
    record_audit(
        db,
        action="followup.reschedule",
        user=user,
        entity_type="follow_up",
        entity_id=appointment.id,
        before={"scheduled_date": str(appointment.scheduled_date), "status": "scheduled"},
        after={
            "new_id": str(replacement.id),
            "scheduled_date": str(replacement.scheduled_date),
            "reason": payload.reason,
        },
        request=request,
    )
    db.commit()
    db.refresh(replacement)
    return FollowUpOut.model_validate(replacement)


@router.delete("/{followup_id}")
def delete_followup(
    followup_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    appointment = _get_followup(db, user, followup_id)
    if appointment.patient_user_id != user.id and user.role != "system_admin":
        raise not_found("Follow-up not found")
    appointment.deleted_at = utcnow()
    record_audit(
        db,
        action="followup.delete",
        user=user,
        entity_type="follow_up",
        entity_id=appointment.id,
        request=request,
    )
    db.commit()
    return {"detail": "Follow-up removed"}
