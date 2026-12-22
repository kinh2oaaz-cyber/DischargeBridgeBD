"""Recovery tracking, wound observations and the recovery timeline.

Patient-reported data. Warning escalation uses the deterministic engine only;
no AI runs on this path.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request, not_found
from app.core.security import get_current_user
from app.models import (
    ROLE_CAREGIVER,
    ROLE_PATIENT,
    ROLE_SYSTEM_ADMIN,
    AuditLog,
    SymptomCheckIn,
    SymptomEntry,
    User,
    WoundObservation,
    utcnow,
)
from app.schemas.common import Page
from app.schemas.recovery import (
    CatalogueOut,
    CheckInCreate,
    CheckInItemOut,
    CheckInOut,
    CheckInUpdate,
    OverviewOut,
    SymptomCatalogueItem,
    SymptomOut,
    TimelinePageOut,
    WarningSummaryOut,
    WoundOut,
)
from app.services.audit import record_audit
from app.services.documents import (
    DocumentTooLarge,
    InvalidDocument,
    resolve_stored_path,
    safe_download_name,
    store_document,
)
from app.services.recovery import (
    CATALOGUE_BY_KEY,
    SYMPTOM_CATALOGUE,
    checkin_warning_text,
    pain_label,
    record_warning_from_text,
)
from app.services.timeline import build_overview, build_timeline

router = APIRouter(prefix="/recovery", tags=["recovery"])

PAIN_SCALE = [
    {"key": "none", "min": 0, "max": 0},
    {"key": "mild", "min": 1, "max": 3},
    {"key": "moderate", "min": 4, "max": 6},
    {"key": "severe", "min": 7, "max": 10},
]


def _resolve_patient(
    db: Session,
    user: User,
    *,
    discharge_record_id: uuid.UUID | None,
    patient_id: uuid.UUID | None,
) -> uuid.UUID:
    from app.services.authz import require_patient_access
    from app.services.records import resolve_patient_for_write

    if discharge_record_id is not None:
        return resolve_patient_for_write(db, user, discharge_record_id, "discharges")
    if patient_id is not None:
        require_patient_access(db, user, patient_id, scope="discharges")
        return patient_id
    if user.role == ROLE_PATIENT:
        return user.id
    raise bad_request("Select the patient or a discharge record", code="patient_required")


def _read_patient(db: Session, user: User, patient_id: uuid.UUID | None) -> uuid.UUID:
    from app.services.authz import require_patient_access

    target = patient_id or user.id
    require_patient_access(db, user, target, scope="discharges")
    return target


def _audit_non_owner_read(db: Session, user: User, patient_id: uuid.UUID, resource: str, request: Request) -> None:
    from app.services.audit import record_patient_access

    if user.id != patient_id:
        record_patient_access(
            db, user=user, patient_user_id=patient_id, resource=resource, request=request
        )
        db.commit()


def _checkin_out(db: Session, checkin: SymptomCheckIn, warning: dict | None) -> CheckInOut:
    symptoms = (
        db.execute(select(SymptomEntry).where(SymptomEntry.checkin_id == checkin.id))
        .scalars()
        .all()
    )
    return CheckInOut(
        checkin=CheckInItemOut.model_validate(checkin),
        symptoms=[SymptomOut.model_validate(row) for row in symptoms],
        warning=WarningSummaryOut(**(warning or {"disclaimer": ""})),
        pain_label=pain_label(checkin.pain_score),
    )


def _wound_out(wound: WoundObservation, warning: dict) -> WoundOut:
    return WoundOut(
        id=wound.id,
        patient_user_id=wound.patient_user_id,
        discharge_record_id=wound.discharge_record_id,
        observed_at=wound.observed_at,
        notes=wound.notes,
        redness=wound.redness,
        swelling=wound.swelling,
        fluid_discharge=wound.fluid_discharge,
        bleeding=wound.bleeding,
        appearance_change=wound.appearance_change,
        has_photo=bool(wound.photo_path),
        created_by=wound.created_by,
        created_at=wound.created_at,
        warning=WarningSummaryOut(**warning),
    )


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
@router.get("/catalogue", response_model=CatalogueOut)
def symptom_catalogue() -> CatalogueOut:
    return CatalogueOut(
        symptoms=[SymptomCatalogueItem(**item) for item in SYMPTOM_CATALOGUE],
        pain_scale=PAIN_SCALE,
    )


# ---------------------------------------------------------------------------
# Check-ins
# ---------------------------------------------------------------------------
@router.post("/checkins", response_model=CheckInOut, status_code=status.HTTP_201_CREATED)
def create_checkin(
    payload: CheckInCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckInOut:
    patient_id = _resolve_patient(
        db, user, discharge_record_id=payload.discharge_record_id, patient_id=payload.patient_id
    )

    checkin = SymptomCheckIn(
        patient_user_id=patient_id,
        discharge_record_id=payload.discharge_record_id,
        overall_feeling=payload.overall_feeling,
        pain_score=payload.pain_score,
        pain_location=payload.pain_location,
        pain_trend=payload.pain_trend,
        sleep_quality=payload.sleep_quality,
        appetite=payload.appetite,
        mobility=payload.mobility,
        temperature_c=payload.temperature_c,
        systolic=payload.systolic,
        diastolic=payload.diastolic,
        blood_glucose=payload.blood_glucose,
        oxygen_saturation=payload.oxygen_saturation,
        notes=payload.notes,
        created_by=user.id,
    )
    db.add(checkin)
    db.flush()

    symptom_rows = []
    for item in payload.symptoms:
        catalogue = CATALOGUE_BY_KEY.get(item.symptom_key or "")
        row = SymptomEntry(
            checkin_id=checkin.id,
            patient_user_id=patient_id,
            symptom_key=item.symptom_key,
            label_en=catalogue["en"] if catalogue else None,
            label_bn=catalogue["bn"] if catalogue else None,
            custom_text=item.custom_text,
            severity=item.severity,
            started_at=item.started_at,
            trend=item.trend,
            notes=item.notes,
        )
        db.add(row)
        symptom_rows.append(row)
    db.flush()

    warning = record_warning_from_text(
        db,
        patient_user_id=patient_id,
        discharge_record_id=payload.discharge_record_id,
        text=checkin_warning_text(checkin, symptom_rows),
        actor=user,
        request=request,
    )
    record_audit(
        db,
        action="recovery.checkin_create",
        user=user,
        entity_type="symptom_checkin",
        entity_id=checkin.id,
        after={
            "overall_feeling": checkin.overall_feeling,
            "pain_score": checkin.pain_score,
            "symptoms": len(symptom_rows),
            "warning_events": warning["events_created"],
        },
        request=request,
    )
    db.commit()
    db.refresh(checkin)
    return _checkin_out(db, checkin, warning)


@router.get("/checkins", response_model=Page[CheckInItemOut])
def list_checkins(
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[CheckInItemOut]:
    target = _read_patient(db, user, patient_id)
    stmt = select(SymptomCheckIn).where(SymptomCheckIn.patient_user_id == target)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(SymptomCheckIn.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[CheckInItemOut](
        items=[CheckInItemOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/checkins/{checkin_id}", response_model=CheckInOut)
def get_checkin(
    checkin_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckInOut:
    checkin = db.get(SymptomCheckIn, checkin_id)
    if checkin is None:
        raise not_found("Check-in not found")
    from app.services.authz import require_patient_access

    require_patient_access(db, user, checkin.patient_user_id, scope="discharges")
    _audit_non_owner_read(db, user, checkin.patient_user_id, "recovery_checkin", request)
    return _checkin_out(db, checkin, None)


@router.patch("/checkins/{checkin_id}", response_model=CheckInOut)
def update_checkin(
    checkin_id: uuid.UUID,
    payload: CheckInUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckInOut:
    checkin = db.get(SymptomCheckIn, checkin_id)
    if checkin is None:
        raise not_found("Check-in not found")
    from app.services.authz import require_patient_access

    require_patient_access(db, user, checkin.patient_user_id, scope="discharges")
    if user.role not in (ROLE_PATIENT, ROLE_CAREGIVER, ROLE_SYSTEM_ADMIN):
        raise HTTPException(status_code=403, detail="Only the patient or a caregiver can edit a check-in")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    if (data.get("systolic") is None) != (data.get("diastolic") is None) and (
        "systolic" in data or "diastolic" in data
    ):
        if checkin.systolic is None or checkin.diastolic is None:
            raise bad_request("Enter both blood pressure numbers or neither")

    before = {key: str(getattr(checkin, key)) for key in data}
    for key, value in data.items():
        setattr(checkin, key, value)
    record_audit(
        db,
        action="recovery.checkin_update",
        user=user,
        entity_type="symptom_checkin",
        entity_id=checkin.id,
        before=before,
        after={key: str(value) for key, value in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(checkin)
    return _checkin_out(db, checkin, None)


@router.get("/checkins/{checkin_id}/history")
def checkin_history(
    checkin_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    checkin = db.get(SymptomCheckIn, checkin_id)
    if checkin is None:
        raise not_found("Check-in not found")
    from app.services.authz import require_patient_access

    require_patient_access(db, user, checkin.patient_user_id, scope="discharges")
    rows = (
        db.execute(
            select(AuditLog)
            .where(
                AuditLog.entity_type == "symptom_checkin",
                AuditLog.entity_id == str(checkin.id),
            )
            .order_by(AuditLog.created_at.desc())
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": str(row.id),
                "action": row.action,
                "actor_user_id": str(row.actor_user_id) if row.actor_user_id else None,
                "at": row.created_at.isoformat(),
                "before": row.before,
                "after": row.after,
            }
            for row in rows
        ]
    }


# ---------------------------------------------------------------------------
# Wound observations
# ---------------------------------------------------------------------------
@router.post("/wounds", response_model=WoundOut, status_code=status.HTTP_201_CREATED)
def create_wound_observation(
    request: Request,
    notes: str | None = Form(default=None),
    redness: bool = Form(default=False),
    swelling: bool = Form(default=False),
    fluid_discharge: bool = Form(default=False),
    bleeding: bool = Form(default=False),
    appearance_change: bool = Form(default=False),
    observed_at: datetime | None = Form(default=None),
    discharge_record_id: uuid.UUID | None = Form(default=None),
    patient_id: uuid.UUID | None = Form(default=None),
    photo: UploadFile | None = File(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WoundOut:
    target = _resolve_patient(
        db, user, discharge_record_id=discharge_record_id, patient_id=patient_id
    )
    if not any([redness, swelling, fluid_discharge, bleeding, appearance_change, (notes or "").strip()]):
        raise bad_request("Record at least one observation", code="empty_observation")

    wound = WoundObservation(
        patient_user_id=target,
        discharge_record_id=discharge_record_id,
        observed_at=observed_at or utcnow(),
        notes=(notes or "").strip() or None,
        redness=redness,
        swelling=swelling,
        fluid_discharge=fluid_discharge,
        bleeding=bleeding,
        appearance_change=appearance_change,
        created_by=user.id,
    )

    if photo is not None and photo.filename:
        data = photo.file.read(5 * 1024 * 1024 + 1)
        if photo.content_type not in ("image/jpeg", "image/png"):
            raise HTTPException(status_code=422, detail="Wound photos must be JPG or PNG images")
        try:
            stored = store_document(
                filename=photo.filename, declared_type=photo.content_type, data=data
            )
        except DocumentTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except InvalidDocument as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        wound.photo_path = stored.stored_path
        wound.photo_content_type = stored.content_type
        wound.photo_sha256 = stored.sha256
        wound.photo_original_filename = photo.filename[:300]

    db.add(wound)
    db.flush()

    text_parts = [notes or ""]
    for flag, phrase in (
        (redness, "wound redness"),
        (swelling, "wound swelling"),
        (fluid_discharge, "pus from wound"),
        (bleeding, "bleeding from wound"),
        (appearance_change, "wound appearance changed"),
    ):
        if flag:
            text_parts.append(phrase)
    warning = record_warning_from_text(
        db,
        patient_user_id=target,
        discharge_record_id=discharge_record_id,
        text=" ".join(text_parts),
        actor=user,
        request=request,
    )
    record_audit(
        db,
        action="recovery.wound_observation",
        user=user,
        entity_type="wound_observation",
        entity_id=wound.id,
        after={"has_photo": bool(wound.photo_path), "warning_events": warning["events_created"]},
        request=request,
    )
    db.commit()
    db.refresh(wound)
    return _wound_out(wound, warning)


@router.get("/wounds", response_model=Page[WoundOut])
def list_wound_observations(
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[WoundOut]:
    target = _read_patient(db, user, patient_id)
    stmt = select(WoundObservation).where(WoundObservation.patient_user_id == target)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(WoundObservation.observed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    empty_warning = {"disclaimer": ""}
    return Page[WoundOut](
        items=[_wound_out(row, empty_warning) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/wounds/{wound_id}/photo")
def download_wound_photo(
    wound_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    wound = db.get(WoundObservation, wound_id)
    if wound is None or not wound.photo_path:
        raise not_found("Photo not found")
    from app.services.authz import require_patient_access

    require_patient_access(db, user, wound.patient_user_id, scope="discharges")
    try:
        path = resolve_stored_path(wound.photo_path)
    except FileNotFoundError as exc:
        raise not_found("The stored photo is missing") from exc
    _audit_non_owner_read(db, user, wound.patient_user_id, "wound_photo", request)
    return FileResponse(
        path,
        media_type=wound.photo_content_type or "application/octet-stream",
        filename=safe_download_name(wound.photo_original_filename or "wound-photo"),
    )


# ---------------------------------------------------------------------------
# Timeline & overview
# ---------------------------------------------------------------------------
@router.get("/timeline", response_model=TimelinePageOut)
def recovery_timeline(
    patient_id: uuid.UUID | None = Query(default=None),
    categories: str | None = Query(default=None, description="Comma separated category list"),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TimelinePageOut:
    target = _read_patient(db, user, patient_id)
    category_list = [item.strip() for item in categories.split(",") if item.strip()] if categories else None
    result = build_timeline(
        db,
        target,
        categories=category_list,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return TimelinePageOut(**result)


@router.get("/insights")
def recovery_insights(
    patient_id: uuid.UUID | None = Query(default=None),
    days: int = Query(30, ge=7, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Deterministic observations from the patient's own recorded data."""
    from app.services.insights import build_insights

    target = _read_patient(db, user, patient_id)
    return build_insights(db, target, days=days)


@router.get("/overview", response_model=OverviewOut)
def recovery_overview(
    patient_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OverviewOut:
    target = _read_patient(db, user, patient_id)
    return OverviewOut(**build_overview(db, target))
