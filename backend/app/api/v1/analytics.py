"""Analytics endpoints (Module K).

All endpoints return aggregates only. The hospital view never includes a
patient identifier - it is a quality-improvement view, not a chart review.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import forbidden
from app.core.security import get_current_user
from app.models import (
    ROLE_HOSPITAL_ADMIN,
    ROLE_PROFESSIONAL,
    ROLE_SYSTEM_ADMIN,
    CareTask,
    DischargeRecord,
    ExtractedDischargeData,
    FollowUpAppointment,
    MedicationLog,
    MedicationOrder,
    Notification,
    RecoveryGuide,
    User,
    WarningEvent,
)
from app.schemas.system import (
    ActivityItem,
    AdherenceSummary,
    DischargeDayCount,
    DocumentationGaps,
    FollowUpCompletion,
    FollowUpSummary,
    HospitalAnalyticsOut,
    NotificationCounts,
    OverviewOut,
    PatientAnalyticsOut,
    RecordCounts,
    RoleCounts,
    SupportActivity,
    TaskSummary,
)
from app.services.authz import require_patient_access, require_professional
from app.services.schedule import adherence as compute_adherence

router = APIRouter(prefix="/analytics", tags=["analytics"])

_RANGES = {"7d": 7, "30d": 30, "90d": 90}


def _days(range_value: str) -> int:
    if range_value not in _RANGES:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="range must be one of 7d, 30d, 90d",
        )
    return _RANGES[range_value]


@router.get("/patient", response_model=PatientAnalyticsOut)
def patient_analytics(
    range_value: str = Query("30d", alias="range"),
    patient_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PatientAnalyticsOut:
    days = _days(range_value)
    target = patient_id or user.id
    require_patient_access(db, user, target)

    today = datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)

    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.patient_user_id == target,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    adherence = compute_adherence(db, list(orders), days)

    appointments = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.patient_user_id == target,
                FollowUpAppointment.deleted_at.is_(None),
                FollowUpAppointment.scheduled_date >= first,
                FollowUpAppointment.scheduled_date <= today,
            )
        )
        .scalars()
        .all()
    )
    followups = FollowUpSummary(
        scheduled=sum(1 for a in appointments if a.status in ("scheduled", "rescheduled")),
        completed=sum(1 for a in appointments if a.status == "completed"),
        missed=sum(1 for a in appointments if a.status == "missed"),
    )

    tasks = (
        db.execute(select(CareTask).where(CareTask.patient_user_id == target)).scalars().all()
    )
    task_summary = TaskSummary(
        pending=sum(1 for t in tasks if t.status == "pending"),
        done=sum(1 for t in tasks if t.status == "done"),
    )

    # Activity: real events in range, newest first, capped at 50.
    events: list[ActivityItem] = []
    since = datetime.combine(first, datetime.min.time(), tzinfo=timezone.utc)
    order_names = {order.id: order.name for order in orders}

    logs = db.execute(
        select(MedicationLog).where(
            MedicationLog.patient_user_id == target,
            MedicationLog.scheduled_for >= since,
            MedicationLog.status == "taken",
        )
    ).scalars()
    for log in logs:
        events.append(
            ActivityItem(
                date=log.scheduled_for.date(),
                type="medication",
                label=f"Took {order_names.get(log.order_id, 'medicine')}",
            )
        )

    completed = db.execute(
        select(FollowUpAppointment).where(
            FollowUpAppointment.patient_user_id == target,
            FollowUpAppointment.completed_at.is_not(None),
            FollowUpAppointment.completed_at >= since,
        )
    ).scalars()
    for appointment in completed:
        events.append(
            ActivityItem(
                date=appointment.completed_at.date(),
                type="followup",
                label="Attended follow-up" + (f" - {appointment.purpose}" if appointment.purpose else ""),
            )
        )

    done_tasks = db.execute(
        select(CareTask).where(
            CareTask.patient_user_id == target,
            CareTask.completed_at.is_not(None),
            CareTask.completed_at >= since,
        )
    ).scalars()
    for task in done_tasks:
        events.append(ActivityItem(date=task.completed_at.date(), type="task", label=f"Completed {task.title}"))

    records = db.execute(
        select(DischargeRecord).where(
            DischargeRecord.patient_user_id == target,
            DischargeRecord.created_at >= since,
            DischargeRecord.deleted_at.is_(None),
        )
    ).scalars()
    for record in records:
        events.append(
            ActivityItem(date=record.created_at.date(), type="discharge", label=f"Added {record.title or 'discharge record'}")
        )

    events.sort(key=lambda item: item.date, reverse=True)
    return PatientAnalyticsOut(
        adherence=AdherenceSummary(
            expected=adherence["expected"], taken=adherence["taken"], rate=adherence["rate"]
        ),
        followups=followups,
        tasks=task_summary,
        activity=events[:50],
    )


@router.get("/hospital", response_model=HospitalAnalyticsOut)
def hospital_analytics(
    range_value: str = Query("30d", alias="range"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HospitalAnalyticsOut:
    days = _days(range_value)
    today = datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)

    hospital_id: uuid.UUID | None = None
    if user.role == ROLE_PROFESSIONAL:
        require_professional(user)
        hospital_id = user.professional_profile.hospital_id
        if hospital_id is None:
            raise forbidden("Your professional profile is not linked to a hospital")
    elif user.role == ROLE_HOSPITAL_ADMIN:
        # Hospital administrators are isolated to their assigned facility.
        hospital_id = user.hospital_id
        if hospital_id is None:
            raise forbidden("Your administrator account is not linked to a hospital yet")
    elif user.role != ROLE_SYSTEM_ADMIN:
        raise forbidden("Only professionals and administrators can view hospital analytics")

    record_filter = [
        DischargeRecord.deleted_at.is_(None),
        DischargeRecord.created_at
        >= datetime.combine(first, datetime.min.time(), tzinfo=timezone.utc),
    ]
    if hospital_id is not None:
        record_filter.append(DischargeRecord.hospital_id == hospital_id)

    per_day = dict(
        db.execute(
            select(func.date(DischargeRecord.created_at), func.count())
            .where(*record_filter)
            .group_by(func.date(DischargeRecord.created_at))
        ).all()
    )
    discharges = [
        DischargeDayCount(
            date=today - timedelta(days=offset),
            count=int(per_day.get(today - timedelta(days=offset), 0)),
        )
        for offset in range(days - 1, -1, -1)
    ]

    appointment_filter = [
        FollowUpAppointment.deleted_at.is_(None),
        FollowUpAppointment.scheduled_date >= first,
        FollowUpAppointment.scheduled_date <= today,
    ]
    if hospital_id is not None:
        appointment_filter.append(FollowUpAppointment.hospital_id == hospital_id)
    status_rows = dict(
        db.execute(
            select(FollowUpAppointment.status, func.count())
            .where(*appointment_filter)
            .group_by(FollowUpAppointment.status)
        ).all()
    )
    completed = int(status_rows.get("completed", 0))
    missed = int(status_rows.get("missed", 0))
    followup_completion = FollowUpCompletion(
        completed=completed,
        missed=missed,
        rate=round(completed / max(completed + missed, 1), 4),
    )

    record_ids_stmt = select(DischargeRecord.id).where(*record_filter)
    current_extractions = (
        db.execute(
            select(ExtractedDischargeData).where(
                ExtractedDischargeData.is_current.is_(True),
                ExtractedDischargeData.discharge_record_id.in_(record_ids_stmt),
            )
        )
        .scalars()
        .all()
    )
    documentation_gaps = DocumentationGaps(
        needs_review=sum(1 for row in current_extractions if row.needs_review),
        missing_fields_total=sum(len(row.missing_fields or []) for row in current_extractions),
    )

    patient_ids = db.execute(
        select(DischargeRecord.patient_user_id).where(*record_filter)
    ).scalars().all()
    warnings_count = db.execute(
        select(func.count())
        .select_from(WarningEvent)
        .where(WarningEvent.patient_user_id.in_(patient_ids))
    ).scalar_one()
    notifications_count = db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id.in_(patient_ids))
    ).scalar_one()
    support_activity = SupportActivity(
        records=sum(discharges_item.count for discharges_item in discharges),
        warnings=int(warnings_count),
        notifications=int(notifications_count),
    )

    return HospitalAnalyticsOut(
        discharges=discharges,
        followup_completion=followup_completion,
        documentation_gaps=documentation_gaps,
        support_activity=support_activity,
    )


def build_overview(db: Session) -> OverviewOut:
    by_role = dict(
        db.execute(
            select(User.role, func.count()).where(User.deleted_at.is_(None)).group_by(User.role)
        ).all()
    )
    users = RoleCounts(total=sum(int(v) for v in by_role.values()), by_role={k: int(v) for k, v in by_role.items()})

    by_status = dict(
        db.execute(
            select(DischargeRecord.status, func.count())
            .where(DischargeRecord.deleted_at.is_(None))
            .group_by(DischargeRecord.status)
        ).all()
    )
    records = RecordCounts(total=sum(int(v) for v in by_status.values()), by_status={k: int(v) for k, v in by_status.items()})

    needs_review = db.execute(
        select(func.count())
        .select_from(ExtractedDischargeData)
        .where(ExtractedDischargeData.is_current.is_(True), ExtractedDischargeData.needs_review.is_(True))
    ).scalar_one()

    guides = dict(
        db.execute(
            select(RecoveryGuide.review_status, func.count())
            .where(RecoveryGuide.deleted_at.is_(None))
            .group_by(RecoveryGuide.review_status)
        ).all()
    )
    warnings = dict(
        db.execute(select(WarningEvent.status, func.count()).group_by(WarningEvent.status)).all()
    )
    delivery = dict(
        db.execute(
            select(Notification.delivery_status, func.count()).group_by(Notification.delivery_status)
        ).all()
    )
    read = db.execute(
        select(func.count()).select_from(Notification).where(Notification.read_at.is_not(None))
    ).scalar_one()
    unread = db.execute(
        select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
    ).scalar_one()

    return OverviewOut(
        users=users,
        records=records,
        extractions_needing_review=int(needs_review),
        guides_by_status={k: int(v) for k, v in guides.items()},
        warnings_by_status={k: int(v) for k, v in warnings.items()},
        notifications=NotificationCounts(
            pending=int(delivery.get("pending", 0)),
            sent=int(delivery.get("sent", 0)),
            not_sent=int(delivery.get("not_sent", 0)),
            read=int(read),
            unread=int(unread),
        ),
    )


@router.get("/overview", response_model=OverviewOut)
def overview(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> OverviewOut:
    if user.role != ROLE_SYSTEM_ADMIN:
        raise forbidden("Only administrators can view the platform overview")
    return build_overview(db)
