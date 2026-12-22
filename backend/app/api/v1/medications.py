"""Medication schedule endpoints (Module D).

Safety invariant: a MedicationOrder is the doctor's prescription. Humans
create, correct and stop it (every change audited); AI is never involved here.
MedicationLogs record the patient's activity and are never merged into orders.
"""

from __future__ import annotations

import uuid
from datetime import date, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import bad_request, conflict, not_found
from app.core.security import enforce_rate_limit, get_current_user
from app.models import (
    MedicationLog,
    MedicationOrder,
    MedicationSchedule,
    User,
    utcnow,
)
from app.schemas.care import (
    AdherenceOut,
    MedicationCreate,
    MedicationHistoryItem,
    MedicationLogCorrectionIn,
    MedicationLogIn,
    MedicationLogOut,
    MedicationOrderOut,
    MedicationUpdate,
    ScheduleSlotOut,
    StopMedicationIn,
)
from app.schemas.common import Page
from app.services.audit import record_audit, record_patient_access
from app.services.authz import accessible_patient_ids, require_patient_access
from app.services.records import resolve_patient_for_write
from app.services.schedule import adherence as compute_adherence
from app.services.schedule import (
    day_slots,
    parse_time,
    slot_label,
)

router = APIRouter(prefix="/medications", tags=["medications"])

_AUDITED_FIELDS = ("dosage_text", "frequency_text", "start_date", "end_date")


def _get_order(db: Session, user: User, order_id: uuid.UUID, scope: str = "medications") -> MedicationOrder:
    order = db.get(MedicationOrder, order_id)
    if order is None or order.deleted_at is not None:
        raise not_found("Medication not found")
    require_patient_access(db, user, order.patient_user_id, scope=scope)
    return order


def _target_patient(db: Session, user: User, patient_id: uuid.UUID | None, scope: str) -> uuid.UUID:
    target = patient_id or user.id
    require_patient_access(db, user, target, scope=scope)
    return target


@router.get("", response_model=Page[MedicationOrderOut])
def list_medications(
    status_filter: str | None = Query(default=None, alias="status"),
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[MedicationOrderOut]:
    stmt = select(MedicationOrder).where(MedicationOrder.deleted_at.is_(None))
    if patient_id is not None:
        require_patient_access(db, user, patient_id, scope="medications")
        stmt = stmt.where(MedicationOrder.patient_user_id == patient_id)
    else:
        ids = accessible_patient_ids(db, user, scope="medications")
        if ids is not None:
            stmt = stmt.where(MedicationOrder.patient_user_id.in_(ids))
    if status_filter:
        stmt = stmt.where(MedicationOrder.status == status_filter)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(MedicationOrder.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[MedicationOrderOut](
        items=[MedicationOrderOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=MedicationOrderOut, status_code=status.HTTP_201_CREATED)
def create_medication(
    payload: MedicationCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationOrderOut:
    patient_id = resolve_patient_for_write(db, user, payload.discharge_record_id, "medications")

    order = MedicationOrder(
        discharge_record_id=payload.discharge_record_id,
        patient_user_id=patient_id,
        name=payload.name,
        generic_name=payload.generic_name,
        dosage_text=payload.dosage_text,
        frequency_text=payload.frequency_text,
        times_per_day=payload.times_per_day,
        route=payload.route,
        start_date=payload.start_date,
        end_date=payload.end_date,
        duration_text=payload.duration_text,
        special_instructions=payload.special_instructions,
        source=payload.source,
        created_by=user.id,
        confirmed_by=user.id,
        confirmed_at=utcnow(),
    )
    db.add(order)
    db.flush()
    for item in payload.schedule_times or []:
        slot = parse_time(item)
        db.add(MedicationSchedule(order_id=order.id, time_of_day=slot, label=slot_label(slot)))

    record_audit(
        db,
        action="medication.create",
        user=user,
        entity_type="medication_order",
        entity_id=order.id,
        after={"name": order.name, "source": order.source, "patient_user_id": str(patient_id)},
        request=request,
    )
    db.commit()
    db.refresh(order)
    return MedicationOrderOut.model_validate(order)


@router.get("/schedule", response_model=list[ScheduleSlotOut])
def medication_day(
    date_param: date = Query(alias="date"),
    patient_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ScheduleSlotOut]:
    patient = _target_patient(db, user, patient_id, "medications")
    if patient != user.id:
        record_patient_access(db, user=user, patient_user_id=patient, resource="medication_schedule")
        db.commit()
    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.patient_user_id == patient,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    return [ScheduleSlotOut(**slot) for slot in day_slots(db, list(orders), date_param)]


@router.get("/adherence", response_model=AdherenceOut)
def medication_adherence(
    days: int = Query(30, ge=1, le=365),
    patient_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdherenceOut:
    patient = _target_patient(db, user, patient_id, "medications")
    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.patient_user_id == patient,
                MedicationOrder.deleted_at.is_(None),
                MedicationOrder.status.in_(("active", "stopped")),
            )
        )
        .scalars()
        .all()
    )
    return AdherenceOut(**compute_adherence(db, list(orders), days))


@router.get("/history", response_model=Page[MedicationHistoryItem])
def medication_history(
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[MedicationHistoryItem]:
    """Chronological medicine activity (what was taken/skipped/missed and why)."""
    target = _target_patient(db, user, patient_id, "medications")
    stmt = (
        select(MedicationLog, MedicationOrder.name)
        .join(MedicationOrder, MedicationOrder.id == MedicationLog.order_id)
        .where(MedicationLog.patient_user_id == target)
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(MedicationLog.scheduled_for.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return Page[MedicationHistoryItem](
        items=[
            MedicationHistoryItem(
                id=log.id,
                order_id=log.order_id,
                medicine_name=name,
                scheduled_for=log.scheduled_for,
                status=log.status,
                reason=log.reason,
                note=log.note,
                taken_at=log.taken_at,
                recorded_by=log.recorded_by,
                created_at=log.created_at,
                updated_at=log.updated_at,
            )
            for log, name in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/logs/{log_id}", response_model=MedicationLogOut)
def correct_medication_log(
    log_id: uuid.UUID,
    payload: MedicationLogCorrectionIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationLogOut:
    """Correct an accidental tracking entry (audited, never the prescription)."""
    log = db.get(MedicationLog, log_id)
    if log is None:
        raise not_found("Medicine record not found")
    order = db.get(MedicationOrder, log.order_id)
    if order is None or order.deleted_at is not None:
        raise not_found("Medicine record not found")
    require_patient_access(db, user, order.patient_user_id, scope="medications")
    if user.role not in ("patient", "caregiver", "system_admin"):
        raise HTTPException(status_code=403, detail="Only the patient or a caregiver can correct a record")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    if "reason" in data and data["reason"] is not None and (data.get("status", log.status) == "taken"):
        raise bad_request("A reason is only recorded for a skipped or missed dose")

    before = {"status": log.status, "reason": log.reason, "note": log.note}
    if "status" in data and data["status"] is not None:
        log.status = data["status"]
        log.taken_at = utcnow() if log.status == "taken" else None
        if log.status == "taken":
            log.reason = None
    if "reason" in data:
        log.reason = data["reason"]
    if "note" in data:
        log.note = data["note"]
    log.recorded_by = user.id

    record_audit(
        db,
        action="medication.log_correct",
        user=user,
        entity_type="medication_log",
        entity_id=log.id,
        before=before,
        after={"status": log.status, "reason": log.reason, "note": log.note},
        request=request,
    )
    db.commit()
    db.refresh(log)
    return MedicationLogOut.model_validate(log)


@router.get("/{order_id}", response_model=MedicationOrderOut)
def get_medication(
    order_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationOrderOut:
    order = _get_order(db, user, order_id)
    if order.patient_user_id != user.id:
        record_patient_access(db, user=user, patient_user_id=order.patient_user_id, resource="medication")
        db.commit()
    return MedicationOrderOut.model_validate(order)


@router.patch("/{order_id}", response_model=MedicationOrderOut)
def update_medication(
    order_id: uuid.UUID,
    payload: MedicationUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationOrderOut:
    order = _get_order(db, user, order_id)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")

    if "start_date" in data and "end_date" in data:
        if data["start_date"] and data["end_date"] and data["end_date"] < data["start_date"]:
            raise bad_request("End date cannot be before the start date")

    before = {key: getattr(order, key) for key in data if key in _AUDITED_FIELDS and hasattr(order, key)}
    for key, value in data.items():
        if key == "schedule_times":
            continue
        setattr(order, key, value)

    if "schedule_times" in data:
        for schedule in order.schedules:
            schedule.is_active = False
        existing = {schedule.time_of_day: schedule for schedule in order.schedules}
        for item in data["schedule_times"] or []:
            slot = parse_time(item)
            if slot in existing:
                existing[slot].is_active = True
            else:
                db.add(MedicationSchedule(order_id=order.id, time_of_day=slot, label=slot_label(slot)))

    record_audit(
        db,
        action="medication.correct",
        user=user,
        entity_type="medication_order",
        entity_id=order.id,
        before={k: str(v) for k, v in before.items()},
        after={k: str(v) for k, v in data.items() if k in _AUDITED_FIELDS},
        request=request,
    )
    db.commit()
    db.refresh(order)
    return MedicationOrderOut.model_validate(order)


@router.post("/{order_id}/stop", response_model=MedicationOrderOut)
def stop_medication(
    order_id: uuid.UUID,
    payload: StopMedicationIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationOrderOut:
    order = _get_order(db, user, order_id)
    if order.status != "active":
        raise conflict("This medication is not active", code="invalid_order_state")

    order.status = "stopped"
    order.stopped_by = user.id
    order.stopped_at = utcnow()
    order.stop_reason = payload.reason
    record_audit(
        db,
        action="medication.stop",
        user=user,
        entity_type="medication_order",
        entity_id=order.id,
        before={"status": "active"},
        after={"status": "stopped", "reason": payload.reason},
        request=request,
    )
    db.commit()
    db.refresh(order)
    return MedicationOrderOut.model_validate(order)


@router.delete("/{order_id}")
def delete_medication(
    order_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, user, order_id)
    if order.patient_user_id != user.id and user.role != "system_admin":
        raise not_found("Medication not found")
    order.deleted_at = utcnow()
    record_audit(
        db,
        action="medication.delete",
        user=user,
        entity_type="medication_order",
        entity_id=order.id,
        request=request,
    )
    db.commit()
    return {"detail": "Medication removed"}


@router.post("/{order_id}/logs", response_model=MedicationLogOut)
def upsert_medication_log(
    order_id: uuid.UUID,
    payload: MedicationLogIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MedicationLogOut:
    order = _get_order(db, user, order_id)
    enforce_rate_limit(f"medlog:{user.id}", settings.API_RATE_LIMIT_PER_MINUTE)

    scheduled_for = payload.scheduled_for
    if scheduled_for.tzinfo is None:
        scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
    scheduled_for = scheduled_for.astimezone(timezone.utc)

    log = db.execute(
        select(MedicationLog).where(
            MedicationLog.order_id == order.id,
            MedicationLog.scheduled_for == scheduled_for,
        )
    ).scalar_one_or_none()

    taken_at = utcnow() if payload.status == "taken" else None
    reason = None if payload.status == "taken" else payload.reason
    if log is None:
        log = MedicationLog(
            order_id=order.id,
            patient_user_id=order.patient_user_id,
            scheduled_for=scheduled_for,
            status=payload.status,
            taken_at=taken_at,
            reason=reason,
            note=payload.note,
            recorded_by=user.id,
        )
        db.add(log)
        action = "medication.log_create"
    else:
        log.status = payload.status
        log.taken_at = taken_at
        log.reason = reason
        log.note = payload.note
        log.recorded_by = user.id
        action = "medication.log_update"

    record_audit(
        db,
        action=action,
        user=user,
        entity_type="medication_log",
        entity_id=order.id,
        after={"scheduled_for": scheduled_for.isoformat(), "status": payload.status, "reason": reason},
        request=request,
    )
    db.commit()
    db.refresh(log)
    return MedicationLogOut.model_validate(log)
