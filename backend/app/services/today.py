"""The unified "Today" experience.

Consolidates existing records (medicine slots, care tasks, follow-ups, the
daily check-in and open warnings) into one day view. It never duplicates or
writes data itself - it reads, and the UI acts through the existing endpoints.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CareTask,
    FollowUpAppointment,
    MedicationOrder,
    SymptomCheckIn,
    WarningEvent,
)
from app.services.schedule import day_slots, parse_time, slot_instant

_STATUS_RANK = {"overdue": 0, "pending": 1, "done": 2}


def _item(
    *,
    kind: str,
    item_id: str,
    title: str,
    status: str,
    ref_id: str | None = None,
    subtitle: str | None = None,
    at: datetime | None = None,
    slot: str | None = None,
    detail: str | None = None,
) -> dict:
    return {
        "id": item_id,
        "kind": kind,
        "ref_id": ref_id,
        "title": title,
        "subtitle": subtitle,
        "status": status,
        "at": at.isoformat() if at else None,
        "slot": slot,
        "detail": detail,
    }


def build_today(
    db: Session, patient_user_id: uuid.UUID, *, now: datetime | None = None
) -> dict:
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(timezone.utc).date()
    day_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
    items: list[dict] = []

    # --- medicines scheduled today ---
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
    for entry in day_slots(db, list(orders), today):
        instant = slot_instant(today, parse_time(entry["slot_time"]))
        log = entry["log"]
        if log is not None and log.status in ("taken", "skipped"):
            status = "done"
        elif instant < now:
            status = "overdue"
        else:
            status = "pending"
        items.append(
            _item(
                kind="medicine",
                item_id=f"medicine:{entry['order_id']}:{entry['slot_time']}",
                ref_id=str(entry["order_id"]),
                title=entry["name"],
                subtitle=entry["dosage_text"],
                status=status,
                at=instant,
                slot=entry["slot_time"],
                detail=entry["slot_label"],
            )
        )

    # --- care tasks that need attention today ---
    tasks = (
        db.execute(
            select(CareTask).where(
                CareTask.patient_user_id == patient_user_id,
                CareTask.status.in_(("pending", "assigned", "in_progress")),
            )
        )
        .scalars()
        .all()
    )
    for task in tasks:
        if task.due_date is not None and task.due_date > today:
            continue  # not relevant today
        overdue = task.due_date is not None and task.due_date < today
        items.append(
            _item(
                kind="task",
                item_id=f"task:{task.id}",
                ref_id=str(task.id),
                title=task.title,
                subtitle=task.description,
                status="overdue" if overdue else "pending",
                detail=task.task_type,
            )
        )

    # --- follow-ups today ---
    appointments = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.patient_user_id == patient_user_id,
                FollowUpAppointment.deleted_at.is_(None),
                FollowUpAppointment.scheduled_date == today,
                FollowUpAppointment.status.in_(("scheduled", "rescheduled")),
            )
        )
        .scalars()
        .all()
    )
    for appointment in appointments:
        at = (
            datetime.combine(today, appointment.scheduled_time, tzinfo=timezone.utc)
            if appointment.scheduled_time
            else None
        )
        items.append(
            _item(
                kind="followup",
                item_id=f"followup:{appointment.id}",
                ref_id=str(appointment.id),
                title=appointment.purpose or "Follow-up appointment",
                subtitle=appointment.hospital_name or appointment.doctor_name,
                status="pending",
                at=at,
            )
        )

    # --- daily check-in ---
    checkin = db.execute(
        select(SymptomCheckIn)
        .where(
            SymptomCheckIn.patient_user_id == patient_user_id,
            SymptomCheckIn.created_at >= day_start,
        )
        .order_by(SymptomCheckIn.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    items.append(
        _item(
            kind="checkin",
            item_id=f"checkin:{checkin.id}" if checkin else "checkin:pending",
            title="Daily check-in",
            status="done" if checkin else "pending",
            at=checkin.created_at if checkin else None,
            detail=str(checkin.overall_feeling) if checkin else None,
        )
    )

    items.sort(
        key=lambda item: (
            _STATUS_RANK[item["status"]],
            item["at"] is None,
            item["at"] or "",
        )
    )

    counts = {
        "done": sum(1 for item in items if item["status"] == "done"),
        "pending": sum(1 for item in items if item["status"] == "pending"),
        "overdue": sum(1 for item in items if item["status"] == "overdue"),
    }

    warnings = (
        db.execute(
            select(WarningEvent)
            .where(
                WarningEvent.patient_user_id == patient_user_id,
                WarningEvent.status.in_(("open", "acknowledged")),
            )
            .order_by(WarningEvent.created_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    next_followup = db.execute(
        select(FollowUpAppointment)
        .where(
            FollowUpAppointment.patient_user_id == patient_user_id,
            FollowUpAppointment.deleted_at.is_(None),
            FollowUpAppointment.status.in_(("scheduled", "rescheduled")),
            FollowUpAppointment.scheduled_date >= today,
        )
        .order_by(FollowUpAppointment.scheduled_date.asc())
        .limit(1)
    ).scalar_one_or_none()

    return {
        "date": today.isoformat(),
        "items": items,
        "counts": counts,
        "warnings": [
            {"id": str(row.id), "title": row.title, "level": row.level, "status": row.status}
            for row in warnings
        ],
        "next_followup": (
            {
                "id": str(next_followup.id),
                "date": next_followup.scheduled_date.isoformat(),
                "time": next_followup.scheduled_time.isoformat() if next_followup.scheduled_time else None,
                "purpose": next_followup.purpose,
                "doctor": next_followup.doctor_name,
            }
            if next_followup
            else None
        ),
        "checkin_done": checkin is not None,
    }
