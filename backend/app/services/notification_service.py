"""Notification generation (reminders) and delivery honesty.

Design rule: a notification row is only marked `sent` when the delivery
actually happened. An in-app row *is* the delivery. Email reminders are not
delivered by this milestone, so they are always recorded as `not_sent` -
never claimed.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    CareTask,
    FollowUpAppointment,
    MedicationOrder,
    Notification,
    UserPreference,
    utcnow,
)
from app.services.schedule import day_slots, slot_instant

REMINDER_GRACE = timedelta(hours=3)
FOLLOWUP_WINDOW = timedelta(hours=48)

DEFAULT_PREFS = {
    "medication_reminders": True,
    "followup_reminders": True,
    "care_task_reminders": True,
    "caregiver_updates": True,
    "channel": "in_app",
}


def get_prefs(db: Session, user_id: uuid.UUID) -> dict:
    prefs = db.get(UserPreference, user_id)
    stored = (prefs.notification_prefs or {}) if prefs is not None else {}
    return {**DEFAULT_PREFS, **stored}


def _create(
    db: Session,
    *,
    user_id: uuid.UUID,
    type: str,
    title: str,
    body: str,
    data: dict,
    channel: str,
    severity: str = "info",
) -> Notification:
    in_app = channel == "in_app"
    notification = Notification(
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        data=data,
        severity=severity,
        channel=channel,
        # In-app: the row is the delivery. Email: not delivered by this build.
        delivery_status="sent" if in_app else "not_sent",
        delivered_at=utcnow() if in_app else None,
        scheduled_for=utcnow(),
    )
    db.add(notification)
    return notification


def generate_due_reminders(db: Session, now: datetime | None = None) -> int:
    """Create medication and follow-up reminders that are due.

    Idempotent for the same minute: existing notifications for the same
    medication slot or appointment are never re-created.
    """
    now = now or datetime.now(timezone.utc)
    today = now.date()
    created = 0

    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.status == "active",
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    prefs_cache: dict[uuid.UUID, dict] = {}

    def prefs_for(user_id: uuid.UUID) -> dict:
        if user_id not in prefs_cache:
            prefs_cache[user_id] = get_prefs(db, user_id)
        return prefs_cache[user_id]

    # Existing medication reminders (same order + slot) are never duplicated.
    recent = db.execute(
        select(Notification).where(
            Notification.type == "medication_reminder",
            Notification.created_at >= now - timedelta(days=2),
        )
    ).scalars()
    seen_slots = {
        (row.data or {}).get("order_id") + "|" + (row.data or {}).get("scheduled_for", "")
        for row in recent
        if isinstance(row.data, dict)
    }

    for slot in day_slots(db, list(orders), today):
        instant = slot_instant(today, _parse(slot["slot_time"]))
        if instant > now or now - instant > REMINDER_GRACE:
            continue
        if slot["log"] is not None:
            continue
        order = next(order for order in orders if order.id == slot["order_id"])
        prefs = prefs_for(order.patient_user_id)
        if not prefs.get("medication_reminders", True):
            continue
        marker = f"{order.id}|{instant.isoformat()}"
        if marker in seen_slots:
            continue
        _create(
            db,
            user_id=order.patient_user_id,
            type="medication_reminder",
            title=f"Time for {order.name}",
            body=f"{order.dosage_text or 'Your medicine'} was scheduled at {slot['slot_time']}.",
            data={"order_id": str(order.id), "scheduled_for": instant.isoformat()},
            channel=prefs.get("channel", "in_app"),
        )
        seen_slots.add(marker)
        created += 1

    # Follow-ups in the next 48 hours.
    upcoming = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.status == "scheduled",
                FollowUpAppointment.deleted_at.is_(None),
                FollowUpAppointment.scheduled_date >= today,
                FollowUpAppointment.scheduled_date <= (now + FOLLOWUP_WINDOW).date(),
            )
        )
        .scalars()
        .all()
    )
    existing_followups = {
        (row.data or {}).get("appointment_id")
        for row in db.execute(
            select(Notification).where(Notification.type == "followup_reminder")
        ).scalars()
        if isinstance(row.data, dict)
    }
    for appointment in upcoming:
        if str(appointment.id) in existing_followups:
            continue
        prefs = prefs_for(appointment.patient_user_id)
        if not prefs.get("followup_reminders", True):
            continue
        _create(
            db,
            user_id=appointment.patient_user_id,
            type="followup_reminder",
            title="Upcoming follow-up",
            body=(
                f"You have a follow-up on {appointment.scheduled_date.isoformat()}"
                + (f" at {appointment.scheduled_time.strftime('%H:%M')}" if appointment.scheduled_time else "")
                + (f" with {appointment.doctor_name}" if appointment.doctor_name else "")
                + "."
            ),
            data={"appointment_id": str(appointment.id)},
            channel=prefs.get("channel", "in_app"),
        )
        existing_followups.add(str(appointment.id))
        created += 1

    # Care tasks: due soon (today/tomorrow) or overdue, once per task per kind.
    tasks = (
        db.execute(
            select(CareTask).where(
                CareTask.status.in_(("pending", "assigned", "in_progress")),
                CareTask.due_date.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    existing_task_notes = {
        ((row.data or {}).get("task_id"), (row.data or {}).get("kind"))
        for row in db.execute(select(Notification).where(Notification.type == "care_task")).scalars()
        if isinstance(row.data, dict)
    }
    for task in tasks:
        target_user = task.assigned_to_user_id or task.patient_user_id
        prefs = prefs_for(target_user)
        if not prefs.get("care_task_reminders", True):
            continue
        if task.due_date < today:
            kind = "overdue"
        elif task.due_date <= today + timedelta(days=1):
            kind = "due_soon"
        else:
            continue
        marker = (str(task.id), kind)
        if marker in existing_task_notes:
            continue
        notify(
            db,
            user_id=target_user,
            type="care_task",
            title=(
                f"Care task overdue: {task.title}"
                if kind == "overdue"
                else f"Care task due soon: {task.title}"
            ),
            body=f"Due {task.due_date.isoformat()}.",
            severity="warning" if kind == "overdue" else "info",
            title_bn=(
                f"পরিচর্যার কাজ সময় পার হয়েছে: {task.title}"
                if kind == "overdue"
                else f"শীঘ্রই পরিচর্যার কাজ বাকি: {task.title}"
            ),
            body_bn=f"শেষ তারিখ {task.due_date.isoformat()}।",
            data={"task_id": str(task.id), "kind": kind},
        )
        existing_task_notes.add(marker)
        created += 1

    db.commit()
    return created


def _parse(value: str):
    from app.services.schedule import parse_time

    return parse_time(value)


def notify(
    db: Session,
    *,
    user_id: uuid.UUID,
    type: str,
    title: str,
    body: str,
    data: dict | None = None,
    severity: str = "info",
    title_bn: str | None = None,
    body_bn: str | None = None,
) -> Notification:
    """Create a notification for a user, honouring their channel preference.

    The delivery status is always honest: in-app rows are delivered by
    existing; email rows are `not_sent` because this build does not send them.
    Bangla variants travel in `data` for the localized UI.
    """
    prefs = get_prefs(db, user_id)
    payload = dict(data or {})
    if title_bn:
        payload["title_bn"] = title_bn
    if body_bn:
        payload["body_bn"] = body_bn
    return _create(
        db,
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        data=payload,
        channel=prefs.get("channel", "in_app"),
        severity=severity,
    )


def smtp_configured() -> bool:
    return bool(settings.SMTP_HOST)
