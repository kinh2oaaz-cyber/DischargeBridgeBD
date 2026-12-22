"""Administration endpoints (Module L).

System administrators manage accounts, hospitals, settings and the review
queue. Every change is audited, and administrators can never escalate or
deactivate themselves by accident.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.analytics import build_overview
from app.core.database import get_db
from app.core.errors import bad_request, not_found
from app.core.security import require_roles
from app.models import (
    ROLE_PROFESSIONAL,
    ROLE_SYSTEM_ADMIN,
    AuditLog,
    AuthSession,
    DischargeRecord,
    ExtractedDischargeData,
    Hospital,
    Notification,
    ProfessionalProfile,
    RecoveryGuide,
    SystemSetting,
    User,
    utcnow,
)
from app.schemas.auth import UserOut
from app.schemas.common import Page
from app.schemas.system import (
    AdminUserOut,
    AdminUserUpdate,
    AuditActor,
    AuditLogOut,
    ClinicalQueueItem,
    HospitalCreate,
    HospitalOut,
    HospitalUpdate,
    NotificationStatsOut,
    OverviewOut,
    ProfessionalVerifyIn,
    ProfessionalVerifyOut,
    SettingOut,
    SettingUpdate,
)
from app.services.audit import record_audit

router = APIRouter(prefix="/admin", tags=["admin"])

_SETTING_KEY_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _admin(user: User = Depends(require_roles(ROLE_SYSTEM_ADMIN))) -> User:
    return user


@router.get("/stats", response_model=OverviewOut)
def admin_stats(admin: User = Depends(_admin), db: Session = Depends(get_db)) -> OverviewOut:
    return build_overview(db)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


@router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    role: str | None = Query(default=None, max_length=30),
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> Page[AdminUserOut]:
    stmt = select(User).where(User.deleted_at.is_(None))
    if role:
        stmt = stmt.where(User.role == role)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[AdminUserOut](
        items=[AdminUserOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> AdminUserOut:
    target = db.get(User, user_id)
    if target is None or target.deleted_at is not None:
        raise not_found("User not found")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    if target.id == admin.id:
        if "role" in data and data["role"] != admin.role:
            raise bad_request("You cannot change your own role")
        if data.get("is_active") is False:
            raise bad_request("You cannot deactivate your own account")

    before = {key: getattr(target, key) for key in data}
    if data.get("hospital_id") is not None:
        hospital = db.get(Hospital, data["hospital_id"])
        if hospital is None or hospital.deleted_at is not None:
            raise not_found("Hospital not found")
    for key, value in data.items():
        setattr(target, key, value)

    if data.get("is_active") is False:
        db.execute(
            AuthSession.__table__.update()
            .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    record_audit(
        db,
        action="admin.user_update",
        user=admin,
        entity_type="user",
        entity_id=target.id,
        before={k: str(v) for k, v in before.items()},
        after={k: str(v) for k, v in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(target)
    return AdminUserOut.model_validate(target)


# ---------------------------------------------------------------------------
# Hospitals
# ---------------------------------------------------------------------------


@router.get("/hospitals", response_model=Page[HospitalOut])
def list_hospitals(
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> Page[HospitalOut]:
    stmt = select(Hospital).where(Hospital.deleted_at.is_(None))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Hospital.name.ilike(pattern), Hospital.district.ilike(pattern)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(Hospital.name.asc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[HospitalOut](
        items=[HospitalOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/hospitals", response_model=HospitalOut, status_code=status.HTTP_201_CREATED)
def create_hospital(
    payload: HospitalCreate,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> HospitalOut:
    hospital = Hospital(
        name=payload.name,
        district=payload.district,
        address=payload.address,
        phone=payload.phone,
        hospital_type=payload.hospital_type,
    )
    db.add(hospital)
    db.flush()
    record_audit(
        db,
        action="admin.hospital_create",
        user=admin,
        entity_type="hospital",
        entity_id=hospital.id,
        after={"name": hospital.name},
        request=request,
    )
    db.commit()
    db.refresh(hospital)
    return HospitalOut.model_validate(hospital)


@router.patch("/hospitals/{hospital_id}", response_model=HospitalOut)
def update_hospital(
    hospital_id: uuid.UUID,
    payload: HospitalUpdate,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> HospitalOut:
    hospital = db.get(Hospital, hospital_id)
    if hospital is None or hospital.deleted_at is not None:
        raise not_found("Hospital not found")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    before = {key: getattr(hospital, key) for key in data}
    for key, value in data.items():
        setattr(hospital, key, value)
    record_audit(
        db,
        action="admin.hospital_update",
        user=admin,
        entity_type="hospital",
        entity_id=hospital.id,
        before={k: str(v) for k, v in before.items()},
        after={k: str(v) for k, v in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(hospital)
    return HospitalOut.model_validate(hospital)


@router.delete("/hospitals/{hospital_id}")
def delete_hospital(
    hospital_id: uuid.UUID,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> dict:
    hospital = db.get(Hospital, hospital_id)
    if hospital is None or hospital.deleted_at is not None:
        raise not_found("Hospital not found")
    hospital.deleted_at = utcnow()
    record_audit(
        db,
        action="admin.hospital_delete",
        user=admin,
        entity_type="hospital",
        entity_id=hospital.id,
        request=request,
    )
    db.commit()
    return {"detail": "Hospital removed"}


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit_logs(
    action: str | None = Query(default=None, max_length=80),
    actor_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None, max_length=60),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> Page[AuditLogOut]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if from_date:
        stmt = stmt.where(AuditLog.created_at >= datetime.combine(from_date, datetime.min.time(), tzinfo=timezone.utc))
    if to_date:
        stmt = stmt.where(
            AuditLog.created_at
            < datetime.combine(to_date, datetime.min.time(), tzinfo=timezone.utc).replace(hour=23, minute=59, second=59)
        )

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    actor_ids = {row.actor_user_id for row in rows if row.actor_user_id}
    actors = {
        actor.id: actor
        for actor in db.execute(select(User).where(User.id.in_(actor_ids))).scalars()
    } if actor_ids else {}

    items = []
    for row in rows:
        actor = actors.get(row.actor_user_id) if row.actor_user_id else None
        items.append(
            AuditLogOut(
                id=row.id,
                action=row.action,
                actor=(
                    AuditActor(id=actor.id, email=actor.email, full_name=actor.full_name, role=actor.role)
                    if actor
                    else None
                ),
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                ip_address=row.ip_address,
                created_at=row.created_at,
            )
        )
    return Page[AuditLogOut](items=items, total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------------------
# Clinical review queue
# ---------------------------------------------------------------------------


@router.get("/clinical-reviews", response_model=list[ClinicalQueueItem])
def clinical_review_queue(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> list[ClinicalQueueItem]:
    items: list[ClinicalQueueItem] = []

    if status_filter in (None, "needs_review"):
        rows = db.execute(
            select(ExtractedDischargeData, DischargeRecord, User)
            .join(DischargeRecord, DischargeRecord.id == ExtractedDischargeData.discharge_record_id)
            .join(User, User.id == DischargeRecord.patient_user_id)
            .where(ExtractedDischargeData.is_current.is_(True), ExtractedDischargeData.needs_review.is_(True))
            .order_by(ExtractedDischargeData.created_at.desc())
        ).all()
        for extraction, record, patient in rows:
            items.append(
                ClinicalQueueItem(
                    kind="extraction",
                    id=extraction.id,
                    title=f"Extraction v{extraction.version} - {record.title or 'Discharge record'}",
                    status="needs_review",
                    record_id=record.id,
                    patient_name=patient.full_name,
                    discharged_on=record.discharged_on,
                    hospital_name=record.hospital_name,
                    created_at=extraction.created_at,
                )
            )

    if status_filter in (None, "in_review"):
        guides = db.execute(
            select(RecoveryGuide).where(
                RecoveryGuide.review_status == "in_review", RecoveryGuide.deleted_at.is_(None)
            )
        ).scalars()
        for guide in guides:
            items.append(
                ClinicalQueueItem(
                    kind="guide",
                    id=guide.id,
                    title=guide.title_en,
                    status=guide.review_status,
                    created_at=guide.updated_at,
                )
            )

    record_audit(
        db,
        action="admin.view_clinical_queue",
        user=admin,
        entity_type="clinical_queue",
        after={"count": len(items)},
        request=request,
    )
    db.commit()
    return items


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


@router.get("/settings", response_model=list[SettingOut])
def list_settings(
    admin: User = Depends(_admin), db: Session = Depends(get_db)
) -> list[SettingOut]:
    rows = db.execute(select(SystemSetting).order_by(SystemSetting.key)).scalars().all()
    return [SettingOut.model_validate(row) for row in rows]


@router.put("/settings/{key}", response_model=SettingOut)
def upsert_setting(
    key: str,
    payload: SettingUpdate,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> SettingOut:
    if not _SETTING_KEY_RE.match(key) or len(key) > 100:
        raise bad_request(
            "Setting keys must be kebab-case (lowercase letters, numbers, dashes)",
            code="invalid_setting_key",
        )
    setting = db.get(SystemSetting, key)
    if setting is None:
        setting = SystemSetting(key=key, value=payload.value, description=payload.description)
        db.add(setting)
    else:
        setting.value = payload.value
        if payload.description is not None:
            setting.description = payload.description
    setting.updated_by = admin.id
    record_audit(
        db,
        action="admin.setting_update",
        user=admin,
        entity_type="system_setting",
        entity_id=None,
        after={"key": key, "value": payload.value},
        request=request,
    )
    db.commit()
    db.refresh(setting)
    return SettingOut.model_validate(setting)


# ---------------------------------------------------------------------------
# Notification stats + professional verification
# ---------------------------------------------------------------------------


@router.get("/notifications/stats", response_model=NotificationStatsOut)
def notification_stats(
    admin: User = Depends(_admin), db: Session = Depends(get_db)
) -> NotificationStatsOut:
    by_status = dict(
        db.execute(
            select(Notification.delivery_status, func.count()).group_by(Notification.delivery_status)
        ).all()
    )
    by_type = dict(
        db.execute(select(Notification.type, func.count()).group_by(Notification.type)).all()
    )
    return NotificationStatsOut(
        by_status={k: int(v) for k, v in by_status.items()},
        by_type={k: int(v) for k, v in by_type.items()},
    )


@router.post("/professionals/{user_id}/verify", response_model=ProfessionalVerifyOut)
def verify_professional(
    user_id: uuid.UUID,
    payload: ProfessionalVerifyIn,
    request: Request,
    admin: User = Depends(_admin),
    db: Session = Depends(get_db),
) -> ProfessionalVerifyOut:
    target = db.get(User, user_id)
    if target is None or target.deleted_at is not None:
        raise not_found("User not found")
    if target.role != ROLE_PROFESSIONAL:
        raise bad_request("Only professional accounts can be verified", code="not_a_professional")

    if payload.hospital_id is not None:
        hospital = db.get(Hospital, payload.hospital_id)
        if hospital is None or hospital.deleted_at is not None:
            raise not_found("Hospital not found")

    profile = target.professional_profile
    if profile is None:
        profile = ProfessionalProfile(user_id=target.id)
        db.add(profile)
        db.flush()
    if payload.hospital_id is not None:
        profile.hospital_id = payload.hospital_id
    if payload.designation is not None:
        profile.designation = payload.designation
    if payload.department is not None:
        profile.department = payload.department
    profile.is_verified = True
    profile.verified_by = admin.id
    profile.verified_at = utcnow()

    record_audit(
        db,
        action="admin.professional_verify",
        user=admin,
        entity_type="professional_profile",
        entity_id=target.id,
        after={"hospital_id": str(profile.hospital_id) if profile.hospital_id else None},
        request=request,
    )
    db.commit()
    db.refresh(target)
    db.refresh(profile)
    return ProfessionalVerifyOut(
        user=UserOut.model_validate(target),
        professional_profile={
            "user_id": str(profile.user_id),
            "hospital_id": str(profile.hospital_id) if profile.hospital_id else None,
            "designation": profile.designation,
            "department": profile.department,
            "license_number": profile.license_number,
            "is_verified": profile.is_verified,
            "verified_at": profile.verified_at.isoformat() if profile.verified_at else None,
        },
    )
