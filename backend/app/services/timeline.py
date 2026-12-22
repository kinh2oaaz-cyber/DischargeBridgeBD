"""Unified recovery timeline and overview.

Events are aggregated from the existing clinical tables at read time - they are
never duplicated into a separate timeline table. Every event carries its
source so the UI can say where the information came from.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CareTask,
    CareTaskEvent,
    ClinicalReview,
    DischargeRecord,
    FollowUpAppointment,
    MedicationLog,
    MedicationOrder,
    PatientConsent,
    SymptomCheckIn,
    SymptomEntry,
    WarningEvent,
    WoundObservation,
)
from app.services.schedule import adherence as compute_adherence

CATEGORIES = (
    "discharge",
    "medication",
    "symptom",
    "wound",
    "appointment",
    "task",
    "clinical",
    "warning",
)

_SOURCE_PATIENT = "patient_reported"
_SOURCE_DOCUMENT = "hospital_document"
_SOURCE_CLINICIAN = "clinician"
_SOURCE_SYSTEM = "system"


def _event(
    *,
    event_id: str,
    category: str,
    type: str,
    at: datetime,
    title: str,
    source: str,
    status: str | None = None,
    description: str | None = None,
    details: dict | None = None,
) -> dict:
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return {
        "id": event_id,
        "category": category,
        "type": type,
        "at": at.astimezone(timezone.utc),
        "status": status,
        "title": title,
        "description": description,
        "source": source,
        "details": details or {},
    }


def _in_range(value: datetime | None, start: datetime | None, end: datetime | None) -> bool:
    if value is None:
        return False
    if start is not None and value < start:
        return False
    if end is not None and value > end:
        return False
    return True


def _gather(db: Session, patient_user_id: uuid.UUID) -> list[dict]:
    events: list[dict] = []

    records = (
        db.execute(
            select(DischargeRecord).where(
                DischargeRecord.patient_user_id == patient_user_id,
                DischargeRecord.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    record_ids = [record.id for record in records]

    for record in records:
        events.append(
            _event(
                event_id=f"record:{record.id}:created",
                category="discharge",
                type="discharge.created",
                at=record.created_at,
                title=record.title or "Discharge record",
                source=_SOURCE_DOCUMENT,
                status=record.status,
                description=record.hospital_name,
                details={"record_id": str(record.id), "hospital_name": record.hospital_name},
            )
        )
        if record.status in ("reviewed", "verified"):
            events.append(
                _event(
                    event_id=f"record:{record.id}:confirmed",
                    category="discharge",
                    type="discharge.instructions_confirmed",
                    at=record.updated_at,
                    title="Discharge instructions confirmed",
                    source=_SOURCE_DOCUMENT,
                    status=record.status,
                    details={"record_id": str(record.id)},
                )
            )
        if record.verified_at is not None:
            events.append(
                _event(
                    event_id=f"record:{record.id}:verified",
                    category="clinical",
                    type="clinical.record_verified",
                    at=record.verified_at,
                    title="Discharge record verified by a clinician",
                    source=_SOURCE_CLINICIAN,
                    status="verified",
                    details={"record_id": str(record.id)},
                )
            )

    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.patient_user_id == patient_user_id,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    order_names = {order.id: order.name for order in orders}
    for order in orders:
        events.append(
            _event(
                event_id=f"order:{order.id}:started",
                category="medication",
                type="medication.started",
                at=order.created_at,
                title=f"Medicine added: {order.name}",
                source=_SOURCE_DOCUMENT if order.source == "document" else _SOURCE_PATIENT,
                status=order.status,
                description=order.dosage_text,
                details={"order_id": str(order.id), "name": order.name},
            )
        )
        if order.stopped_at is not None:
            events.append(
                _event(
                    event_id=f"order:{order.id}:stopped",
                    category="medication",
                    type="medication.stopped",
                    at=order.stopped_at,
                    title=f"Medicine stopped: {order.name}",
                    source=_SOURCE_CLINICIAN,
                    status="stopped",
                    description=order.stop_reason,
                    details={"order_id": str(order.id)},
                )
            )

    logs = (
        db.execute(
            select(MedicationLog).where(MedicationLog.patient_user_id == patient_user_id)
        )
        .scalars()
        .all()
    )
    for log in logs:
        at = log.taken_at or log.scheduled_for
        events.append(
            _event(
                event_id=f"log:{log.id}",
                category="medication",
                type=f"medication.{log.status}",
                at=at,
                title=f"{order_names.get(log.order_id, 'Medicine')}: {log.status}",
                source=_SOURCE_PATIENT,
                status=log.status,
                details={"order_id": str(log.order_id), "scheduled_for": log.scheduled_for.isoformat()},
            )
        )

    appointments = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.patient_user_id == patient_user_id,
                FollowUpAppointment.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    for appointment in appointments:
        events.append(
            _event(
                event_id=f"followup:{appointment.id}:created",
                category="appointment",
                type="appointment.scheduled",
                at=appointment.created_at,
                title="Follow-up appointment",
                source=_SOURCE_DOCUMENT,
                status=appointment.status,
                description=appointment.purpose,
                details={
                    "followup_id": str(appointment.id),
                    "date": appointment.scheduled_date.isoformat(),
                    "doctor": appointment.doctor_name,
                    "hospital": appointment.hospital_name,
                },
            )
        )
        if appointment.completed_at is not None:
            events.append(
                _event(
                    event_id=f"followup:{appointment.id}:completed",
                    category="appointment",
                    type="appointment.completed",
                    at=appointment.completed_at,
                    title="Follow-up attended",
                    source=_SOURCE_PATIENT,
                    status="completed",
                    details={"followup_id": str(appointment.id)},
                )
            )

    tasks = (
        db.execute(select(CareTask).where(CareTask.patient_user_id == patient_user_id))
        .scalars()
        .all()
    )
    for task in tasks:
        events.append(
            _event(
                event_id=f"task:{task.id}:created",
                category="task",
                type="task.created",
                at=task.created_at,
                title=task.title,
                source=_SOURCE_DOCUMENT if task.discharge_record_id else _SOURCE_PATIENT,
                status=task.status,
                details={"task_id": str(task.id), "task_type": task.task_type},
            )
        )
        if task.completed_at is not None:
            events.append(
                _event(
                    event_id=f"task:{task.id}:completed",
                    category="task",
                    type="task.completed",
                    at=task.completed_at,
                    title=f"Task completed: {task.title}",
                    source=_SOURCE_PATIENT,
                    status="done",
                    details={"task_id": str(task.id)},
                )
            )

    task_events = (
        db.execute(
            select(CareTaskEvent)
            .join(CareTask, CareTask.id == CareTaskEvent.task_id)
            .where(CareTask.patient_user_id == patient_user_id)
        )
        .scalars()
        .all()
    )
    for event in task_events:
        events.append(
            _event(
                event_id=f"taskevent:{event.id}",
                category="task",
                type=f"task.{event.action}",
                at=event.created_at,
                title=f"Task {event.action}",
                source=_SOURCE_PATIENT,
                status=event.to_status,
                details={"task_id": str(event.task_id)},
            )
        )

    checkins = (
        db.execute(
            select(SymptomCheckIn).where(SymptomCheckIn.patient_user_id == patient_user_id)
        )
        .scalars()
        .all()
    )
    for checkin in checkins:
        events.append(
            _event(
                event_id=f"checkin:{checkin.id}",
                category="symptom",
                type="symptom.checkin",
                at=checkin.created_at,
                title="Daily recovery check-in",
                source=_SOURCE_PATIENT,
                status="recorded",
                description=checkin.notes,
                details={
                    "checkin_id": str(checkin.id),
                    "overall_feeling": checkin.overall_feeling,
                    "pain_score": checkin.pain_score,
                },
            )
        )

    symptoms = (
        db.execute(select(SymptomEntry).where(SymptomEntry.patient_user_id == patient_user_id))
        .scalars()
        .all()
    )
    for symptom in symptoms:
        label = symptom.label_en or symptom.custom_text or "Symptom"
        events.append(
            _event(
                event_id=f"symptom:{symptom.id}",
                category="symptom",
                type="symptom.recorded",
                at=symptom.created_at,
                title=label,
                source=_SOURCE_PATIENT,
                status=symptom.trend,
                details={"severity": symptom.severity, "symptom_id": str(symptom.id)},
            )
        )

    wounds = (
        db.execute(select(WoundObservation).where(WoundObservation.patient_user_id == patient_user_id))
        .scalars()
        .all()
    )
    for wound in wounds:
        events.append(
            _event(
                event_id=f"wound:{wound.id}",
                category="wound",
                type="wound.observed",
                at=wound.observed_at,
                title="Wound observation",
                source=_SOURCE_PATIENT,
                status="recorded",
                details={
                    "wound_id": str(wound.id),
                    "redness": wound.redness,
                    "swelling": wound.swelling,
                    "fluid_discharge": wound.fluid_discharge,
                    "bleeding": wound.bleeding,
                },
            )
        )

    warnings = (
        db.execute(select(WarningEvent).where(WarningEvent.patient_user_id == patient_user_id))
        .scalars()
        .all()
    )
    for warning in warnings:
        events.append(
            _event(
                event_id=f"warning:{warning.id}:created",
                category="warning",
                type="warning.recorded",
                at=warning.created_at,
                title=warning.title,
                source=_SOURCE_PATIENT if warning.source == "user_reported" else _SOURCE_SYSTEM,
                status=warning.level,
                details={"warning_id": str(warning.id), "level": warning.level},
            )
        )
        if warning.resolved_at is not None:
            events.append(
                _event(
                    event_id=f"warning:{warning.id}:resolved",
                    category="warning",
                    type="warning.resolved",
                    at=warning.resolved_at,
                    title=f"Warning resolved: {warning.title}",
                    source=_SOURCE_CLINICIAN,
                    status="resolved",
                    details={"warning_id": str(warning.id)},
                )
            )

    if record_ids:
        reviews = (
            db.execute(
                select(ClinicalReview).where(
                    ClinicalReview.target_type == "discharge_record",
                    ClinicalReview.target_id.in_(record_ids),
                )
            )
            .scalars()
            .all()
        )
        for review in reviews:
            events.append(
                _event(
                    event_id=f"review:{review.id}",
                    category="clinical",
                    type=f"clinical.review_{review.action}",
                    at=review.created_at,
                    title=f"Clinician {review.action} a discharge record",
                    source=_SOURCE_CLINICIAN,
                    status=review.action,
                    description=review.comment,
                    details={"record_id": str(review.target_id)},
                )
            )

    return events


def build_timeline(
    db: Session,
    patient_user_id: uuid.UUID,
    *,
    categories: list[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    if categories:
        unknown = set(categories) - set(CATEGORIES)
        if unknown:
            from fastapi import HTTPException

            raise HTTPException(status_code=422, detail=f"Unknown timeline category: {sorted(unknown)}")

    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc) if date_from else None
    end = (
        datetime.combine(date_to, time.max, tzinfo=timezone.utc) if date_to else None
    )

    events = _gather(db, patient_user_id)
    events = [
        event
        for event in events
        if (not categories or event["category"] in categories)
        and (start is None or event["at"] >= start)
        and (end is None or event["at"] <= end)
    ]
    events.sort(key=lambda event: event["at"], reverse=True)

    total = len(events)
    start_index = (page - 1) * page_size
    window = events[start_index : start_index + page_size]
    return {
        "items": window,
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": list(CATEGORIES),
    }


def build_overview(db: Session, patient_user_id: uuid.UUID) -> dict:
    """Recovery overview + milestones derived from real events only."""
    from datetime import datetime as _dt

    today = _dt.now(timezone.utc).date()

    records = (
        db.execute(
            select(DischargeRecord)
            .where(
                DischargeRecord.patient_user_id == patient_user_id,
                DischargeRecord.deleted_at.is_(None),
            )
            .order_by(DischargeRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    latest = records[0] if records else None
    discharged_on = latest.discharged_on if latest else None
    days_since_discharge = (today - discharged_on).days if discharged_on else None

    tasks = (
        db.execute(select(CareTask).where(CareTask.patient_user_id == patient_user_id))
        .scalars()
        .all()
    )
    pending_tasks = sum(1 for task in tasks if task.status in ("pending", "assigned", "in_progress"))
    done_tasks = sum(1 for task in tasks if task.status == "done")
    task_completion = round(done_tasks / max(done_tasks + pending_tasks, 1), 4)

    upcoming = (
        db.execute(
            select(FollowUpAppointment)
            .where(
                FollowUpAppointment.patient_user_id == patient_user_id,
                FollowUpAppointment.deleted_at.is_(None),
                FollowUpAppointment.status.in_(("scheduled", "rescheduled")),
                FollowUpAppointment.scheduled_date >= today,
            )
            .order_by(FollowUpAppointment.scheduled_date.asc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.patient_user_id == patient_user_id,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    adherence = compute_adherence(db, list(orders), 7)

    recent_checkins = (
        db.execute(
            select(SymptomCheckIn)
            .where(SymptomCheckIn.patient_user_id == patient_user_id)
            .order_by(SymptomCheckIn.created_at.desc())
            .limit(3)
        )
        .scalars()
        .all()
    )

    consents = (
        db.execute(
            select(PatientConsent).where(
                PatientConsent.patient_user_id == patient_user_id,
                PatientConsent.status == "active",
            )
        )
        .scalars()
        .all()
    )
    first_checkin = db.execute(
        select(SymptomCheckIn.created_at)
        .where(SymptomCheckIn.patient_user_id == patient_user_id)
        .order_by(SymptomCheckIn.created_at.asc())
        .limit(1)
    ).scalar_one_or_none()
    completed_followup = db.execute(
        select(FollowUpAppointment.completed_at)
        .where(
            FollowUpAppointment.patient_user_id == patient_user_id,
            FollowUpAppointment.completed_at.is_not(None),
        )
        .order_by(FollowUpAppointment.completed_at.asc())
        .limit(1)
    ).scalar_one_or_none()
    confirmed = next((record for record in records if record.status in ("reviewed", "verified")), None)
    all_tasks_done = bool(tasks) and all(task.status == "done" for task in tasks)

    milestones = [
        {
            "key": "discharge-confirmed",
            "achieved": confirmed is not None,
            "at": confirmed.updated_at.isoformat() if confirmed else None,
        },
        {
            "key": "first-checkin",
            "achieved": first_checkin is not None,
            "at": first_checkin.isoformat() if first_checkin else None,
        },
        {
            "key": "followup-completed",
            "achieved": completed_followup is not None,
            "at": completed_followup.isoformat() if completed_followup else None,
        },
        {
            "key": "caregiver-connected",
            "achieved": bool(consents),
            "at": consents[0].granted_at.isoformat() if consents and consents[0].granted_at else None,
        },
        {
            "key": "care-plan-tasks-completed",
            "achieved": all_tasks_done,
            "at": max((task.completed_at for task in tasks if task.completed_at), default=None).isoformat()
            if all_tasks_done
            else None,
        },
    ]

    return {
        "days_since_discharge": days_since_discharge,
        "discharged_on": discharged_on.isoformat() if discharged_on else None,
        "tasks": {"pending": pending_tasks, "done": done_tasks, "completion": task_completion},
        "upcoming_followups": [
            {
                "id": str(appointment.id),
                "date": appointment.scheduled_date.isoformat(),
                "time": appointment.scheduled_time.isoformat() if appointment.scheduled_time else None,
                "purpose": appointment.purpose,
                "doctor": appointment.doctor_name,
            }
            for appointment in upcoming
        ],
        "adherence": {
            "expected": adherence["expected"],
            "taken": adherence["taken"],
            "rate": adherence["rate"],
        },
        "recent_checkins": [
            {
                "id": str(checkin.id),
                "at": checkin.created_at.isoformat(),
                "overall_feeling": checkin.overall_feeling,
                "pain_score": checkin.pain_score,
            }
            for checkin in recent_checkins
        ],
        "outstanding": pending_tasks + len(upcoming),
        "milestones": milestones,
    }
