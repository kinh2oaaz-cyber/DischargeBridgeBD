"""Discharge records, document uploads and interpretation (Module C).

Access: the patient themself, a caregiver with an active consent covering the
scope, a verified professional of the discharging hospital, or an admin.
Cross-user reads are 404. Interpretation is always presented as unverified
until a human reviews and confirms it.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import bad_request, conflict, not_found
from app.core.security import enforce_rate_limit, get_current_user
from app.models import (
    ROLE_CAREGIVER,
    ROLE_PATIENT,
    ROLE_SYSTEM_ADMIN,
    CareTask,
    ClinicalReview,
    DischargeDocument,
    DischargeRecord,
    ExtractedDischargeData,
    FollowUpAppointment,
    MedicationOrder,
    User,
    WarningEvent,
    utcnow,
)
from app.schemas.care import CareTaskOut, FollowUpOut, MedicationOrderOut
from app.schemas.common import Page
from app.schemas.content import WarningEventOut
from app.schemas.discharge import (
    ConfirmResult,
    DocumentOut,
    ExtractionOut,
    ExtractionUpdate,
    InterpretIn,
    RecordCreate,
    RecordDetailOut,
    RecordOut,
    RecordSummaryItem,
    RecordUpdate,
    SummaryOut,
)
from app.services.audit import record_audit, record_patient_access
from app.services.authz import accessible_patient_ids, require_professional
from app.services.documents import (
    DocumentTooLarge,
    InvalidDocument,
    delete_stored_file,
    resolve_stored_path,
    safe_download_name,
    store_document,
)
from app.services.extraction import groq_client, ocr, pipeline
from app.services.records import get_record_or_404, require_record_access

router = APIRouter(prefix="/discharges", tags=["discharges"])

DISCLAIMER = "AI-generated explanations are educational support, not official medical instructions."
_RECORD_STATUSES = ("draft", "extracted", "reviewed", "verified", "archived")


# ---------------------------------------------------------------------------
# Access helpers
# ---------------------------------------------------------------------------
def _record_for(db: Session, user: User, record_id: uuid.UUID, scope: str = "discharges") -> DischargeRecord:
    record = get_record_or_404(db, record_id)
    require_record_access(db, user, record, scope)
    return record


def _audit_read(db: Session, user: User, record: DischargeRecord, resource: str, request: Request) -> None:
    """Record that a non-owner saw this patient's data, then commit the read."""
    if user.id != record.patient_user_id:
        record_patient_access(
            db, user=user, patient_user_id=record.patient_user_id, resource=resource, request=request
        )
        db.commit()


def _can_interpret(user: User) -> bool:
    return user.role in (ROLE_PATIENT, ROLE_CAREGIVER, ROLE_SYSTEM_ADMIN)


def _current_extraction(db: Session, record_id: uuid.UUID) -> ExtractedDischargeData | None:
    return db.execute(
        select(ExtractedDischargeData).where(
            ExtractedDischargeData.discharge_record_id == record_id,
            ExtractedDischargeData.is_current.is_(True),
        )
    ).scalar_one_or_none()


def _next_version(db: Session, record_id: uuid.UUID) -> int:
    from sqlalchemy import update

    max_version = db.execute(
        select(func.max(ExtractedDischargeData.version)).where(
            ExtractedDischargeData.discharge_record_id == record_id
        )
    ).scalar_one() or 0
    db.execute(
        update(ExtractedDischargeData)
        .where(
            ExtractedDischargeData.discharge_record_id == record_id,
            ExtractedDischargeData.is_current.is_(True),
        )
        .values(is_current=False)
    )
    return max_version + 1


def _document_out(doc: DischargeDocument) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        discharge_record_id=doc.discharge_record_id,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        size_bytes=doc.file_size_bytes,
        sha256=doc.sha256,
        ocr_engine=doc.ocr_engine,
        extraction_status=doc.extraction_status,
        uploaded_by=doc.uploaded_by,
        created_at=doc.created_at,
    )


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------
@router.get("", response_model=Page[RecordSummaryItem])
def list_records(
    record_status: str | None = Query(default=None, alias="status"),
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[RecordSummaryItem]:
    if record_status is not None and record_status not in _RECORD_STATUSES:
        raise HTTPException(status_code=422, detail="Unknown record status")

    stmt = select(DischargeRecord).where(DischargeRecord.deleted_at.is_(None))
    if patient_id is not None:
        from app.services.authz import require_patient_access

        require_patient_access(db, user, patient_id, scope="discharges")
        stmt = stmt.where(DischargeRecord.patient_user_id == patient_id)
    else:
        ids = accessible_patient_ids(db, user, scope="discharges")
        if ids is not None:
            stmt = stmt.where(DischargeRecord.patient_user_id.in_(ids))
    if record_status:
        stmt = stmt.where(DischargeRecord.status == record_status)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(DischargeRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[RecordSummaryItem](
        items=[RecordSummaryItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
def create_record(
    payload: RecordCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordOut:
    if user.role == ROLE_PATIENT:
        patient_id = user.id
        if payload.patient_id is not None and payload.patient_id != user.id:
            raise not_found("Patient not found")
    else:
        if payload.patient_id is None:
            raise bad_request("Select the patient this record belongs to", code="patient_required")
        from app.services.authz import require_patient_access

        require_patient_access(db, user, payload.patient_id, scope="discharges")
        patient_id = payload.patient_id

    hospital_id = None
    if user.role == "professional" and user.professional_profile is not None:
        hospital_id = user.professional_profile.hospital_id

    record = DischargeRecord(
        patient_user_id=patient_id,
        hospital_id=hospital_id,
        hospital_name=payload.hospital_name,
        title=payload.title or "Discharge record",
        admitted_on=payload.admitted_on,
        discharged_on=payload.discharged_on,
        source_text=payload.source_text,
        notes=payload.notes,
        created_by=user.id,
    )
    db.add(record)
    db.flush()
    record_audit(
        db,
        action="discharge.create",
        user=user,
        entity_type="discharge_record",
        entity_id=record.id,
        after={"title": record.title, "patient_user_id": str(patient_id)},
        request=request,
    )
    db.commit()
    db.refresh(record)
    return RecordOut.model_validate(record)


@router.get("/{record_id}", response_model=RecordDetailOut)
def get_record(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordDetailOut:
    record = _record_for(db, user, record_id)
    _audit_read(db, user, record, "discharge_detail", request)

    documents = (
        db.execute(
            select(DischargeDocument)
            .where(
                DischargeDocument.discharge_record_id == record.id,
                DischargeDocument.deleted_at.is_(None),
            )
            .order_by(DischargeDocument.created_at.desc())
        )
        .scalars()
        .all()
    )
    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.discharge_record_id == record.id,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    follow_ups = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.discharge_record_id == record.id,
                FollowUpAppointment.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    tasks = (
        db.execute(select(CareTask).where(CareTask.discharge_record_id == record.id))
        .scalars()
        .all()
    )
    warnings = (
        db.execute(select(WarningEvent).where(WarningEvent.discharge_record_id == record.id))
        .scalars()
        .all()
    )
    current = _current_extraction(db, record.id)

    return RecordDetailOut(
        record=RecordOut.model_validate(record),
        documents=[_document_out(doc) for doc in documents],
        extraction=ExtractionOut.model_validate(current) if current else None,
        medication_orders=[MedicationOrderOut.model_validate(row).model_dump() for row in orders],
        follow_ups=[FollowUpOut.model_validate(row).model_dump() for row in follow_ups],
        care_tasks=[CareTaskOut.model_validate(row).model_dump() for row in tasks],
        warning_events=[WarningEventOut.model_validate(row).model_dump() for row in warnings],
    )


@router.patch("/{record_id}", response_model=RecordOut)
def update_record(
    record_id: uuid.UUID,
    payload: RecordUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordOut:
    record = _record_for(db, user, record_id)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")
    before = {key: str(getattr(record, key)) for key in data}
    for key, value in data.items():
        setattr(record, key, value)
    record_audit(
        db,
        action="discharge.update",
        user=user,
        entity_type="discharge_record",
        entity_id=record.id,
        before=before,
        after={key: str(value) for key, value in data.items()},
        request=request,
    )
    db.commit()
    db.refresh(record)
    return RecordOut.model_validate(record)


@router.delete("/{record_id}")
def delete_record(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    record = _record_for(db, user, record_id)
    if record.patient_user_id != user.id and user.role != ROLE_SYSTEM_ADMIN:
        raise not_found("Record not found")
    record.deleted_at = utcnow()
    record_audit(
        db,
        action="discharge.delete",
        user=user,
        entity_type="discharge_record",
        entity_id=record.id,
        request=request,
    )
    db.commit()
    return {"detail": "Discharge record removed"}


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
@router.post(
    "/{record_id}/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
def upload_document(
    record_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    record = _record_for(db, user, record_id)
    data = file.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Files must be {settings.MAX_UPLOAD_MB} MB or smaller",
        )
    try:
        stored = store_document(
            filename=file.filename or "document", declared_type=file.content_type or "", data=data
        )
    except DocumentTooLarge as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except InvalidDocument as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    doc = DischargeDocument(
        discharge_record_id=record.id,
        original_filename=(file.filename or "document")[:300],
        stored_path=stored.stored_path,
        content_type=stored.content_type,
        file_size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        extraction_status="pending",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.flush()
    record_audit(
        db,
        action="document.upload",
        user=user,
        entity_type="discharge_document",
        entity_id=doc.id,
        after={"content_type": doc.content_type, "size": doc.file_size_bytes},
        request=request,
    )
    db.commit()
    db.refresh(doc)
    return _document_out(doc)


@router.get("/{record_id}/documents", response_model=list[DocumentOut])
def list_documents(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    record = _record_for(db, user, record_id)
    _audit_read(db, user, record, "documents", request)
    rows = (
        db.execute(
            select(DischargeDocument)
            .where(
                DischargeDocument.discharge_record_id == record.id,
                DischargeDocument.deleted_at.is_(None),
            )
            .order_by(DischargeDocument.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [_document_out(row) for row in rows]


@router.get("/{record_id}/documents/{document_id}/download")
def download_document(
    record_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    record = _record_for(db, user, record_id)
    doc = db.get(DischargeDocument, document_id)
    if doc is None or doc.deleted_at is not None or doc.discharge_record_id != record.id:
        raise not_found("Document not found")
    try:
        path = resolve_stored_path(doc.stored_path)
    except FileNotFoundError as exc:
        raise not_found("The stored file is missing") from exc

    _audit_read(db, user, record, "document_download", request)
    return FileResponse(
        path,
        media_type=doc.content_type,
        filename=safe_download_name(doc.original_filename),
    )


@router.delete("/{record_id}/documents/{document_id}")
def delete_document(
    record_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    record = _record_for(db, user, record_id)
    doc = db.get(DischargeDocument, document_id)
    if doc is None or doc.deleted_at is not None or doc.discharge_record_id != record.id:
        raise not_found("Document not found")
    if record.patient_user_id != user.id and user.role != ROLE_SYSTEM_ADMIN:
        raise not_found("Document not found")

    doc.deleted_at = utcnow()
    still_used = db.execute(
        select(DischargeDocument.id).where(
            DischargeDocument.stored_path == doc.stored_path,
            DischargeDocument.deleted_at.is_(None),
            DischargeDocument.id != doc.id,
        )
    ).first()
    if still_used is None:
        delete_stored_file(doc.stored_path)
    record_audit(
        db,
        action="document.delete",
        user=user,
        entity_type="discharge_document",
        entity_id=doc.id,
        request=request,
    )
    db.commit()
    return {"detail": "Document removed"}


# ---------------------------------------------------------------------------
# Interpretation
# ---------------------------------------------------------------------------
@router.post("/{record_id}/interpret", response_model=ExtractionOut)
def interpret_record(
    record_id: uuid.UUID,
    payload: InterpretIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionOut:
    record = _record_for(db, user, record_id)
    if not _can_interpret(user):
        raise HTTPException(status_code=403, detail="Only the patient or their caregiver can run interpretation")
    enforce_rate_limit(f"interpret:{user.id}", settings.AI_RATE_LIMIT_PER_MINUTE)

    doc: DischargeDocument | None = None
    text_engine: str | None = None
    if payload.document_id is not None:
        doc = db.get(DischargeDocument, payload.document_id)
        if doc is None or doc.deleted_at is not None or doc.discharge_record_id != record.id:
            raise not_found("Document not found")
        doc.extraction_status = "processing"
        db.flush()
        try:
            text, text_engine = ocr.extract_text(doc.stored_path, doc.content_type)
        except ocr.NeedsManualText as exc:
            doc.extraction_status = "needs_manual"
            doc.extraction_error = str(exc)[:500]
            db.commit()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        input_kind = "document"
    else:
        text = record.source_text or ""
        if not text.strip():
            raise bad_request("Upload a document or paste the discharge text first")
        input_kind = "manual_text"

    try:
        row = pipeline.run_extraction(
            db,
            record=record,
            document_id=doc.id if doc else None,
            text=text,
            input_kind=input_kind,
            text_engine=text_engine,
            user=user,
        )
    except groq_client.AIProviderUnavailable as exc:
        if doc is not None:
            doc.extraction_status = "failed"
            doc.extraction_error = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except groq_client.AIProviderError as exc:
        if doc is not None:
            doc.extraction_status = "failed"
            doc.extraction_error = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if doc is not None:
        doc.extraction_status = "complete"
        doc.ocr_engine = text_engine
        doc.extraction_error = None
    record_audit(
        db,
        action="extraction.interpret",
        user=user,
        entity_type="extraction",
        entity_id=row.id,
        after={
            "version": row.version,
            "source": row.extraction_source,
            "model": row.model_used,
        },
        request=request,
    )
    db.commit()
    db.refresh(row)
    return ExtractionOut.model_validate(row)


@router.get("/{record_id}/extraction", response_model=ExtractionOut)
def get_current_extraction(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionOut:
    record = _record_for(db, user, record_id)
    _audit_read(db, user, record, "extraction", request)
    row = _current_extraction(db, record.id)
    if row is None:
        raise not_found("No interpretation exists for this record yet")
    return ExtractionOut.model_validate(row)


@router.get("/{record_id}/extractions", response_model=list[ExtractionOut])
def list_extractions(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExtractionOut]:
    record = _record_for(db, user, record_id)
    _audit_read(db, user, record, "extractions", request)
    rows = (
        db.execute(
            select(ExtractedDischargeData)
            .where(ExtractedDischargeData.discharge_record_id == record.id)
            .order_by(ExtractedDischargeData.version.desc())
        )
        .scalars()
        .all()
    )
    return [ExtractionOut.model_validate(row) for row in rows]


@router.put("/{record_id}/extraction", response_model=ExtractionOut)
def correct_extraction(
    record_id: uuid.UUID,
    payload: ExtractionUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionOut:
    record = _record_for(db, user, record_id)
    current = _current_extraction(db, record.id)
    if current is None:
        raise not_found("No interpretation exists for this record yet")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")

    version = _next_version(db, record.id)
    row = ExtractedDischargeData(
        discharge_record_id=record.id,
        document_id=current.document_id,
        version=version,
        is_current=True,
        extraction_source="manual",
        input_kind=current.input_kind,
        patient_name=data.get("patient_name", current.patient_name),
        hospital_name=data.get("hospital_name", current.hospital_name),
        discharge_date=data.get("discharge_date", current.discharge_date),
        diagnosis=data.get("diagnosis", current.diagnosis),
        medications=data.get("medications", current.medications),
        follow_ups=data.get("follow_ups", current.follow_ups),
        investigations=data.get("investigations", current.investigations),
        instructions=data.get("instructions", current.instructions),
        warning_signs=data.get("warning_signs", current.warning_signs),
        explanation_en=data.get("explanation_en", current.explanation_en),
        explanation_bn=data.get("explanation_bn", current.explanation_bn),
        missing_fields=current.missing_fields,
        ambiguous_fields=current.ambiguous_fields,
        needs_review=True,
        model_used="human-correction",
        prompt_version=current.prompt_version,
        raw_response=current.raw_response,
        created_by=user.id,
        reviewed_by=user.id,
        reviewed_at=utcnow(),
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="extraction.correct",
        user=user,
        entity_type="extraction",
        entity_id=row.id,
        before={"version": current.version},
        after={"version": row.version, "fields": sorted(data)},
        request=request,
    )
    db.commit()
    db.refresh(row)
    return ExtractionOut.model_validate(row)


def _times_per_day(frequency: str | None) -> int | None:
    if not frequency:
        return None
    lowered = frequency.lower()
    if "1+0+1" in lowered or "twice" in lowered or "bd" in lowered:
        return 2
    if "1+1+1" in lowered or "three times" in lowered or "tds" in lowered or "tid" in lowered:
        return 3
    if "four times" in lowered or "qid" in lowered:
        return 4
    if "once" in lowered or "od" in lowered:
        return 1
    return None


def _task_type(text: str) -> str:
    lowered = text.lower()
    if "wound" in lowered or "dressing" in lowered or "stitch" in lowered:
        return "wound_care"
    if any(word in lowered for word in ("test", "x-ray", "xray", "cbc", "lab", "investigation", "usg", "ecg")):
        return "investigation"
    if any(word in lowered for word in ("diet", "food", "eat", "salt", "sugar")):
        return "diet"
    if any(word in lowered for word in ("walk", "exercise", "rest", "activity", "lift")):
        return "activity"
    if any(word in lowered for word in ("medicine", "medication", "tablet", "dose")):
        return "medication_education"
    return "other"


@router.post("/{record_id}/extraction/confirm", response_model=ConfirmResult)
def confirm_extraction(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConfirmResult:
    """Turn the current extraction into plan rows. Idempotent by content."""
    record = _record_for(db, user, record_id)
    current = _current_extraction(db, record.id)
    if current is None:
        raise not_found("No interpretation exists for this record yet")

    counts = {"medications": 0, "follow_ups": 0, "tasks": 0, "warnings": 0}

    for item in current.medications or []:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        existing = db.execute(
            select(MedicationOrder.id).where(
                MedicationOrder.discharge_record_id == record.id,
                MedicationOrder.name == name,
                MedicationOrder.dosage_text == item.get("dosage"),
                MedicationOrder.deleted_at.is_(None),
            )
        ).first()
        if existing:
            continue
        db.add(
            MedicationOrder(
                discharge_record_id=record.id,
                patient_user_id=record.patient_user_id,
                name=name[:200],
                dosage_text=(item.get("dosage") or None),
                frequency_text=(item.get("frequency") or None),
                times_per_day=_times_per_day(item.get("frequency")),
                duration_text=(item.get("duration") or None),
                special_instructions=item.get("instructions"),
                source="document",
                status="active",
                confirmed_by=user.id,
                confirmed_at=utcnow(),
                created_by=user.id,
            )
        )
        counts["medications"] += 1

    for item in current.follow_ups or []:
        raw_date = item.get("date")
        if not raw_date:
            continue  # never invent a date
        try:
            scheduled = date.fromisoformat(raw_date)
        except ValueError:
            continue
        existing = db.execute(
            select(FollowUpAppointment.id).where(
                FollowUpAppointment.discharge_record_id == record.id,
                FollowUpAppointment.scheduled_date == scheduled,
                FollowUpAppointment.deleted_at.is_(None),
            )
        ).first()
        if existing:
            continue
        db.add(
            FollowUpAppointment(
                discharge_record_id=record.id,
                patient_user_id=record.patient_user_id,
                hospital_id=record.hospital_id,
                hospital_name=item.get("hospital") or record.hospital_name,
                doctor_name=item.get("doctor"),
                purpose=item.get("purpose"),
                scheduled_date=scheduled,
                investigations=[],
                created_by=user.id,
            )
        )
        counts["follow_ups"] += 1

    for item in current.instructions or []:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        existing = db.execute(
            select(CareTask.id).where(
                CareTask.discharge_record_id == record.id, CareTask.title == text[:255]
            )
        ).first()
        if existing:
            continue
        db.add(
            CareTask(
                discharge_record_id=record.id,
                patient_user_id=record.patient_user_id,
                title=text[:255],
                description=text,
                task_type=_task_type(text),
                created_by=user.id,
            )
        )
        counts["tasks"] += 1

    for item in current.warning_signs or []:
        text = (item.get("text") or "").strip()
        if not text:
            continue
        existing = db.execute(
            select(WarningEvent.id).where(
                WarningEvent.discharge_record_id == record.id, WarningEvent.title == text[:255]
            )
        ).first()
        if existing:
            continue
        level = item.get("level")
        db.add(
            WarningEvent(
                patient_user_id=record.patient_user_id,
                discharge_record_id=record.id,
                level=level if level in ("info", "contact_professional", "urgent_medical_evaluation", "emergency") else "info",
                title=text[:255],
                description=text,
                source="document_extracted",
                status="open",
                recorded_by=user.id,
            )
        )
        counts["warnings"] += 1

    record.status = "reviewed"
    record_audit(
        db,
        action="extraction.confirm",
        user=user,
        entity_type="extraction",
        entity_id=current.id,
        after=counts,
        request=request,
    )
    db.commit()
    return ConfirmResult(
        detail="The extracted information was added to the care plan.",
        created=counts,
    )


@router.post("/{record_id}/verify", response_model=RecordOut)
def verify_record(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecordOut:
    record = get_record_or_404(db, record_id)
    require_professional(user)  # 403 unless a verified professional
    profile = user.professional_profile
    if record.hospital_id is None or profile.hospital_id != record.hospital_id:
        raise HTTPException(
            status_code=403,
            detail="You can only verify records from your own hospital",
        )
    if _current_extraction(db, record.id) is None:
        raise bad_request("There is nothing to verify yet - run interpretation first")
    if record.status == "verified":
        raise conflict("This record is already verified", code="already_verified")

    record.status = "verified"
    record.verified_by = user.id
    record.verified_at = utcnow()
    db.add(
        ClinicalReview(
            reviewer_user_id=user.id,
            target_type="discharge_record",
            target_id=record.id,
            action="approve",
            comment="Discharge record verified by a clinician",
        )
    )
    record_audit(
        db,
        action="discharge.verify",
        user=user,
        entity_type="discharge_record",
        entity_id=record.id,
        after={"status": record.status},
        request=request,
    )
    db.commit()
    db.refresh(record)
    return RecordOut.model_validate(record)


@router.get("/{record_id}/summary.pdf")
def record_summary_pdf(
    record_id: uuid.UUID,
    request: Request,
    lang: str = Query("en", pattern="^(en|bn)$"),
    sections: str | None = Query(default=None, description="Comma separated section names"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Printable summary - authenticated on every request, never a public URL."""
    from app.services.pdf import SECTIONS, build_summary_pdf

    record = _record_for(db, user, record_id)
    wanted = {item.strip() for item in sections.split(",") if item.strip()} if sections else None
    if wanted:
        unknown = wanted - set(SECTIONS)
        if unknown:
            raise HTTPException(status_code=422, detail=f"Unknown section: {sorted(unknown)}")

    content = build_summary_pdf(db, record, lang=lang, sections=wanted, generated_by=user)
    record_audit(
        db,
        action="summary.pdf_generate",
        user=user,
        entity_type="discharge_record",
        entity_id=record.id,
        after={"lang": lang, "sections": sorted(wanted) if wanted else "all"},
        request=request,
    )
    db.commit()

    filename = f"discharge-summary-{record.id.hex[:8]}-{lang}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/{record_id}/summary", response_model=SummaryOut)
def record_summary(
    record_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryOut:
    record = _record_for(db, user, record_id)
    _audit_read(db, user, record, "summary", request)

    patient = db.get(User, record.patient_user_id)
    current = _current_extraction(db, record.id)
    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.discharge_record_id == record.id,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    follow_ups = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.discharge_record_id == record.id,
                FollowUpAppointment.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    tasks = (
        db.execute(select(CareTask).where(CareTask.discharge_record_id == record.id))
        .scalars()
        .all()
    )
    events = (
        db.execute(select(WarningEvent).where(WarningEvent.discharge_record_id == record.id))
        .scalars()
        .all()
    )
    warnings = [
        {"id": str(row.id), "title": row.title, "level": row.level, "status": row.status}
        for row in events
    ]
    if current is not None:
        for sign in current.warning_signs or []:
            warnings.append(
                {"id": None, "title": sign.get("text"), "level": sign.get("level") or "info", "status": "from_document"}
            )

    return SummaryOut(
        record=RecordOut.model_validate(record),
        patient={
            "name": patient.full_name if patient else "Unknown",
            "discharged_on": record.discharged_on.isoformat() if record.discharged_on else None,
            "hospital_name": record.hospital_name,
        },
        diagnosis=current.diagnosis if current else None,
        medications=[MedicationOrderOut.model_validate(row).model_dump(mode="json") for row in orders],
        follow_ups=[FollowUpOut.model_validate(row).model_dump(mode="json") for row in follow_ups],
        care_tasks=[CareTaskOut.model_validate(row).model_dump(mode="json") for row in tasks],
        warnings=warnings,
        explanation_en=current.explanation_en if current else None,
        explanation_bn=current.explanation_bn if current else None,
        disclaimer=DISCLAIMER,
        generated_at=datetime.now(timezone.utc),
    )
