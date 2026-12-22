"""Care task endpoints (wound care, investigations, diet, activity...)."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request, not_found
from app.core.security import get_current_user
from app.models import CareTask, User, utcnow
from app.schemas.care import (
    CareTaskCreate,
    CareTaskEventOut,
    CareTaskOut,
    CareTaskStatusIn,
    CareTaskUpdate,
    TaskAssignIn,
    TaskCompleteIn,
)
from app.schemas.common import Page
from app.services.audit import record_audit, record_patient_access
from app.services.authz import accessible_patient_ids, require_patient_access
from app.services.records import resolve_patient_for_write

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _get_task(db: Session, user: User, task_id: uuid.UUID) -> CareTask:
    task = db.get(CareTask, task_id)
    if task is None:
        raise not_found("Task not found")
    require_patient_access(db, user, task.patient_user_id, scope="tasks")
    return task


@router.get("", response_model=Page[CareTaskOut])
def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    due: date | None = Query(default=None),
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[CareTaskOut]:
    stmt = select(CareTask)
    if patient_id is not None:
        require_patient_access(db, user, patient_id, scope="tasks")
        stmt = stmt.where(CareTask.patient_user_id == patient_id)
    else:
        ids = accessible_patient_ids(db, user, scope="tasks")
        if ids is not None:
            stmt = stmt.where(CareTask.patient_user_id.in_(ids))
    if status_filter:
        stmt = stmt.where(CareTask.status == status_filter)
    if due:
        stmt = stmt.where(CareTask.due_date == due)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(CareTask.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[CareTaskOut](
        items=[CareTaskOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=CareTaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: CareTaskCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    patient_id = resolve_patient_for_write(db, user, payload.discharge_record_id, "tasks")
    task = CareTask(
        discharge_record_id=payload.discharge_record_id,
        patient_user_id=patient_id,
        title=payload.title,
        description=payload.description,
        task_type=payload.task_type,
        due_date=payload.due_date,
        created_by=user.id,
    )
    db.add(task)
    db.flush()
    record_audit(
        db,
        action="task.create",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        after={"title": task.title, "task_type": task.task_type, "patient_user_id": str(patient_id)},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


@router.patch("/{task_id}", response_model=CareTaskOut)
def update_task(
    task_id: uuid.UUID,
    payload: CareTaskUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    task = _get_task(db, user, task_id)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    before = {key: str(getattr(task, key)) for key in data}
    for key, value in data.items():
        setattr(task, key, value)
    record_audit(
        db,
        action="task.update",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        before=before,
        after={key: str(value) for key, value in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


@router.post("/{task_id}/status", response_model=CareTaskOut)
def set_task_status(
    task_id: uuid.UUID,
    payload: CareTaskStatusIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    task = _get_task(db, user, task_id)
    previous = task.status
    _check_transition(previous, payload.status)
    _apply_status(task, payload.status, user)
    _log_event(
        db,
        task,
        actor=user,
        action="status_changed",
        from_status=previous,
        to_status=task.status,
    )
    record_audit(
        db,
        action="task.status",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        before={"status": previous},
        after={"status": task.status},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


# ---------------------------------------------------------------------------
# Shared family care: assignment, acceptance, completion, history
# ---------------------------------------------------------------------------

_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"assigned", "in_progress", "done", "missed", "cancelled"},
    "assigned": {"in_progress", "done", "cancelled", "pending"},
    "in_progress": {"done", "cancelled", "pending"},
    "done": {"pending"},
    "missed": {"pending"},
    "cancelled": {"pending"},
}


def _check_transition(current: str, target: str) -> None:
    if target == current:
        return
    if target not in _TRANSITIONS.get(current, set()):
        from app.core.errors import conflict

        raise conflict(f"Cannot change a '{current}' task to '{target}'", code="invalid_task_transition")


def _apply_status(task: CareTask, target: str, actor: User) -> None:
    task.status = target
    if target == "done":
        task.completed_by = actor.id
        task.completed_at = utcnow()
    elif target in ("pending", "cancelled", "missed"):
        task.completed_by = None
        task.completed_at = None


def _log_event(
    db: Session,
    task: CareTask,
    *,
    actor: User,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
    detail: dict | None = None,
) -> None:
    from app.models import CareTaskEvent

    db.add(
        CareTaskEvent(
            task_id=task.id,
            actor_user_id=actor.id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            detail=detail,
        )
    )


def _require_assigner(user: User) -> None:
    if user.role not in ("patient", "caregiver", "system_admin"):
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Only the patient or a caregiver can assign tasks")


@router.get("/assigned", response_model=Page[CareTaskOut])
def list_assigned_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[CareTaskOut]:
    """Tasks assigned to the current user (the caregiver's own list)."""
    stmt = select(CareTask).where(CareTask.assigned_to_user_id == user.id)
    # Consent is checked live: revoked caregivers stop seeing even assigned tasks.
    allowed_patients = accessible_patient_ids(db, user, scope="tasks")
    if allowed_patients is not None:
        stmt = stmt.where(CareTask.patient_user_id.in_(allowed_patients))
    if status_filter:
        stmt = stmt.where(CareTask.status == status_filter)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(CareTask.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[CareTaskOut](
        items=[CareTaskOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{task_id}", response_model=CareTaskOut)
def get_task(
    task_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    task = _get_task(db, user, task_id)
    if task.patient_user_id != user.id:
        record_patient_access(db, user=user, patient_user_id=task.patient_user_id, resource="task")
        db.commit()
    return CareTaskOut.model_validate(task)


@router.post("/{task_id}/assign", response_model=CareTaskOut)
def assign_task(
    task_id: uuid.UUID,
    payload: TaskAssignIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    from app.models import ROLE_CAREGIVER
    from app.models import User as UserModel
    from app.services.authz import active_consent
    from app.services.notification_service import notify

    task = _get_task(db, user, task_id)
    _require_assigner(user)

    caregiver = db.get(UserModel, payload.caregiver_user_id)
    if caregiver is None or caregiver.role != ROLE_CAREGIVER or caregiver.deleted_at is not None:
        raise not_found("Caregiver not found")
    if active_consent(
        db,
        patient_user_id=task.patient_user_id,
        caregiver_user_id=caregiver.id,
        scope="tasks",
    ) is None:
        from app.core.errors import bad_request

        raise bad_request(
            "This caregiver has no active consent to see this patient's care tasks",
            code="no_consent",
        )

    previous = task.status
    task.assigned_to_user_id = caregiver.id
    task.assigned_by = user.id
    task.assigned_at = utcnow()
    task.priority = payload.priority
    if task.status in ("pending", "cancelled"):
        task.status = "assigned"
    _log_event(
        db,
        task,
        actor=user,
        action="assigned",
        from_status=previous,
        to_status=task.status,
        detail={"caregiver_user_id": str(caregiver.id), "priority": payload.priority, "note": payload.note},
    )
    notify(
        db,
        user_id=caregiver.id,
        type="care_task",
        title=f"New care task: {task.title}",
        body=payload.note or "A patient assigned you a care task.",
        severity="warning" if payload.priority == "high" else "info",
        title_bn=f"নতুন পরিচর্যার কাজ: {task.title}",
        body_bn=payload.note or "একজন রোগী আপনাকে একটি পরিচর্যার কাজ দিয়েছেন।",
        data={"task_id": str(task.id)},
    )
    record_audit(
        db,
        action="task.assign",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        before={"assigned_to": None, "status": previous},
        after={"assigned_to": str(caregiver.id), "status": task.status},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


@router.post("/{task_id}/accept", response_model=CareTaskOut)
def accept_task(
    task_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    task = db.get(CareTask, task_id)
    if task is None or task.assigned_to_user_id != user.id:
        raise not_found("Task not found")
    if task.patient_user_id != user.id:
        # Consent is checked live: a revoked caregiver loses access at once.
        require_patient_access(db, user, task.patient_user_id, scope="tasks")
    if task.status not in ("assigned", "pending"):
        from app.core.errors import conflict

        raise conflict("This task cannot be accepted in its current state", code="invalid_task_transition")

    previous = task.status
    task.status = "in_progress"
    task.accepted_at = utcnow()
    _log_event(db, task, actor=user, action="accepted", from_status=previous, to_status=task.status)
    record_audit(
        db,
        action="task.accept",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        after={"status": task.status},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


@router.post("/{task_id}/complete", response_model=CareTaskOut)
def complete_task(
    task_id: uuid.UUID,
    payload: TaskCompleteIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareTaskOut:
    task = db.get(CareTask, task_id)
    if task is None:
        raise not_found("Task not found")
    # the assignee, or someone with consent over the patient, may complete it
    if task.assigned_to_user_id != user.id:
        require_patient_access(db, user, task.patient_user_id, scope="tasks")
    if task.status in ("done", "cancelled"):
        from app.core.errors import conflict

        raise conflict("This task is already closed", code="invalid_task_transition")

    previous = task.status
    task.status = "done"
    task.completed_by = user.id
    task.completed_at = utcnow()
    task.completion_note = payload.note
    _log_event(
        db,
        task,
        actor=user,
        action="completed",
        from_status=previous,
        to_status=task.status,
        detail={"note": payload.note},
    )
    if task.patient_user_id != user.id:
        from app.services.notification_service import notify

        notify(
            db,
            user_id=task.patient_user_id,
            type="care_task",
            title=f"Care task completed: {task.title}",
            body=payload.note or "A caregiver marked this task as done.",
            severity="info",
            title_bn=f"পরিচর্যার কাজ সম্পন্ন: {task.title}",
            body_bn=payload.note or "একজন যত্নশীল কাজটি সম্পন্ন করেছেন।",
            data={"task_id": str(task.id)},
        )
    record_audit(
        db,
        action="task.complete",
        user=user,
        entity_type="care_task",
        entity_id=task.id,
        before={"status": previous},
        after={"status": task.status},
        request=request,
    )
    db.commit()
    db.refresh(task)
    return CareTaskOut.model_validate(task)


@router.get("/{task_id}/events", response_model=list[CareTaskEventOut])
def task_events(
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CareTaskEventOut]:
    from app.models import CareTaskEvent

    task = _get_task(db, user, task_id)
    rows = (
        db.execute(
            select(CareTaskEvent)
            .where(CareTaskEvent.task_id == task.id)
            .order_by(CareTaskEvent.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [CareTaskEventOut.model_validate(row) for row in rows]
