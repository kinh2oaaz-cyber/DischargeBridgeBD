"""Notification endpoints (Module J)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import get_current_user
from app.models import ROLE_SYSTEM_ADMIN, Notification, User, UserPreference, utcnow
from app.schemas.common import Page
from app.schemas.system import (
    NotificationOut,
    NotificationPreferencesIn,
    NotificationPreferencesOut,
    UnreadCountOut,
)
from app.services.authz import require_staff_role
from app.services.notification_service import DEFAULT_PREFS, generate_due_reminders, get_prefs

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationOut])
def list_notifications(
    unread: bool = Query(default=False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[NotificationOut](
        items=[NotificationOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
def unread_count(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> UnreadCountOut:
    count = db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ).scalar_one()
    return UnreadCountOut(count=count)


@router.post("/read-all")
def mark_all_read(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    rows = db.execute(
        select(Notification).where(
            Notification.user_id == user.id, Notification.read_at.is_(None)
        )
    ).scalars()
    for row in rows:
        row.read_at = utcnow()
    db.commit()
    return {"detail": "All notifications marked as read"}


@router.post("/reminders/run")
def run_reminders(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    require_staff_role(user, ROLE_SYSTEM_ADMIN)
    created = generate_due_reminders(db)
    return {"created": created}


@router.get("/preferences", response_model=NotificationPreferencesOut)
def get_notification_preferences(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> NotificationPreferencesOut:
    return NotificationPreferencesOut(**get_prefs(db, user.id))


@router.put("/preferences", response_model=NotificationPreferencesOut)
def update_notification_preferences(
    payload: NotificationPreferencesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesOut:
    prefs = db.get(UserPreference, user.id)
    if prefs is None:
        prefs = UserPreference(user_id=user.id, notification_prefs={}, ui_prefs={})
        db.add(prefs)
        db.flush()
    merged = {**DEFAULT_PREFS, **(prefs.notification_prefs or {})}
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            merged[key] = value
    prefs.notification_prefs = merged
    db.commit()
    return NotificationPreferencesOut(**get_prefs(db, user.id))


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise not_found("Notification not found")
    if row.read_at is None:
        row.read_at = utcnow()
        db.commit()
        db.refresh(row)
    return NotificationOut.model_validate(row)
