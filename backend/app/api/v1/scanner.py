"""Discharge-paper scanner: multi-page upload -> Gemini understanding.

The Gemini result is stored as a new extraction version that the patient must
review and confirm through the existing extraction/confirm flow. Nothing is
added to the care plan automatically.
"""

from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import bad_request
from app.core.security import enforce_rate_limit, get_current_user
from app.models import (
    DischargeDocument,
    DischargeRecord,
    ExtractedDischargeData,
    User,
    utcnow,
)
from app.schemas.scanner import (
    ScanDocumentOut,
    ScanResponse,
    ScanResult,
)
from app.services import gemini
from app.services.audit import record_audit
from app.services.documents import DocumentTooLarge, InvalidDocument, store_document
from app.services.records import get_record_or_404, require_record_access

router = APIRouter(prefix="/scanner", tags=["scanner"])

MAX_PAGES = 10
_ALLOWED = {"application/pdf", "image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
_PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "scanner_v1.txt"
_PROMPT_VERSION = "scanner_v1"


def _prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _parse_result(raw: str) -> ScanResult:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise gemini.GeminiError("The document reader returned unreadable output.") from exc
    try:
        return ScanResult.model_validate(payload)
    except ValidationError as exc:
        raise gemini.GeminiError("The document reader returned an incomplete result.") from exc


def _valid_iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _persist_scan(
    db: Session,
    *,
    record: DischargeRecord,
    result: ScanResult,
    document_ids: list[uuid.UUID],
    user: User,
) -> ExtractedDischargeData:
    max_version = db.execute(
        select(func.max(ExtractedDischargeData.version)).where(
            ExtractedDischargeData.discharge_record_id == record.id
        )
    ).scalar_one() or 0
    db.execute(
        update(ExtractedDischargeData)
        .where(
            ExtractedDischargeData.discharge_record_id == record.id,
            ExtractedDischargeData.is_current.is_(True),
        )
        .values(is_current=False)
    )

    missing: list[str] = []
    for field in ("patient_name", "hospital_name", "discharge_date", "diagnosis"):
        if not getattr(result, field):
            missing.append(field)
    if not result.medications:
        missing.append("medications")
    if not result.follow_ups:
        missing.append("follow_ups")

    ambiguous = [
        f"{item.field}: {item.reason_for_uncertainty}"[:300] for item in result.uncertain_items
    ]
    for index, medication in enumerate(result.medications):
        if medication.verification_status != "clear":
            ambiguous.append(f"medications[{index}].{medication.verification_status}")
    for index, follow_up in enumerate(result.follow_ups):
        if follow_up.verification_status != "clear":
            ambiguous.append(f"follow_ups[{index}].{follow_up.verification_status}")

    medications = [
        {
            "name": item.name,
            "dosage": " ".join(filter(None, [item.strength, item.dosage])) or None,
            "frequency": item.frequency,
            "duration": item.duration,
            "instructions": " · ".join(
                filter(None, [item.timing, item.special_instructions])
            )
            or None,
            "confidence": None,
            "source_span": item.source_text,
            "verification_status": item.verification_status,
        }
        for item in result.medications
    ]
    follow_ups = []
    for item in result.follow_ups:
        iso = _valid_iso(item.date)
        if item.date and iso is None:
            ambiguous.append(f"follow_ups.date ('{item.date}' is not a calendar date)")
        follow_ups.append(
            {
                "date": iso,
                "time": None,
                "hospital": item.department,
                "doctor": item.clinician,
                "purpose": item.instructions,
                "confidence": None,
                "verification_status": item.verification_status,
            }
        )
    instructions = [
        {"text": item.instruction, "confidence": None, "category": item.category}
        for item in result.recovery_instructions
    ]
    warning_signs = [
        {"text": item.text, "level": None, "confidence": None} for item in result.warning_signs
    ]

    row = ExtractedDischargeData(
        discharge_record_id=record.id,
        document_id=document_ids[0] if document_ids else None,
        version=max_version + 1,
        is_current=True,
        extraction_source="ai",
        input_kind="document",
        patient_name=result.patient_name,
        hospital_name=result.hospital_name,
        discharge_date=date.fromisoformat(result.discharge_date) if _valid_iso(result.discharge_date) else None,
        diagnosis=result.diagnosis,
        medications=medications,
        follow_ups=follow_ups,
        investigations=[],
        instructions=instructions,
        warning_signs=warning_signs,
        explanation_en=None,
        explanation_bn=None,
        missing_fields=missing,
        ambiguous_fields=list(dict.fromkeys(ambiguous)),
        needs_review=True,
        model_used=gemini.model_name(),
        prompt_version=_PROMPT_VERSION,
        raw_response=result.model_dump(mode="json"),
        created_by=user.id,
    )
    db.add(row)
    db.flush()

    if record.status == "draft":
        record.status = "extracted"
    record.updated_at = utcnow()
    db.flush()
    return row


@router.post("/scan", response_model=ScanResponse, status_code=status.HTTP_201_CREATED)
def scan_discharge_paper(
    request: Request,
    files: list[UploadFile] = File(...),
    record_id: uuid.UUID | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanResponse:
    """Read one or more discharge pages with Gemini and store a review version."""
    if not files:
        raise bad_request("Choose at least one page to scan")
    if len(files) > MAX_PAGES:
        raise bad_request(f"At most {MAX_PAGES} pages per scan")
    enforce_rate_limit(f"scan:{user.id}", settings.AI_RATE_LIMIT_PER_MINUTE)

    if record_id is not None:
        record = get_record_or_404(db, record_id)
        require_record_access(db, user, record, "discharges")
    else:
        if user.role != "patient":
            raise bad_request("Select a discharge record first", code="record_required")
        record = DischargeRecord(
            patient_user_id=user.id,
            title="Scanned discharge paper",
            created_by=user.id,
        )
        db.add(record)
        db.flush()

    pages: list[tuple[bytes, str]] = []
    documents: list[DischargeDocument] = []
    for upload in files:
        data = upload.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Files must be {settings.MAX_UPLOAD_MB} MB or smaller",
            )
        if (upload.content_type or "") not in _ALLOWED:
            raise HTTPException(status_code=422, detail="Only PDF, JPG or PNG documents are accepted")
        try:
            stored = store_document(
                filename=upload.filename or "page", declared_type=upload.content_type or "", data=data
            )
        except DocumentTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except InvalidDocument as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        document = DischargeDocument(
            discharge_record_id=record.id,
            original_filename=(upload.filename or "page")[:300],
            stored_path=stored.stored_path,
            content_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            extraction_status="pending",
            uploaded_by=user.id,
        )
        db.add(document)
        documents.append(document)
        pages.append((data, stored.content_type))
    db.flush()

    if not gemini.is_configured():
        for document in documents:
            document.extraction_status = "needs_manual"
            document.extraction_error = "Gemini is not configured on this server"
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="The document reader is not configured on this server. Your pages were saved and you can type the text instead.",
        )

    try:
        raw = gemini.analyze_document(pages, _prompt())
        result = _parse_result(raw)
    except gemini.GeminiUnavailable as exc:
        for document in documents:
            document.extraction_status = "failed"
            document.extraction_error = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except gemini.GeminiError as exc:
        for document in documents:
            document.extraction_status = "failed"
            document.extraction_error = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    row = _persist_scan(
        db,
        record=record,
        result=result,
        document_ids=[document.id for document in documents],
        user=user,
    )
    for document in documents:
        document.extraction_status = "complete"
        document.extraction_error = None
        document.ocr_engine = "gemini"

    record_audit(
        db,
        action="scanner.process",
        user=user,
        entity_type="extraction",
        entity_id=row.id,
        after={
            "record_id": str(record.id),
            "pages": len(documents),
            "medications": len(result.medications),
            "model": gemini.model_name(),
        },
        request=request,
    )
    db.commit()
    db.refresh(row)

    return ScanResponse(
        record_id=record.id,
        extraction_id=row.id,
        version=row.version,
        documents=[
            ScanDocumentOut(
                id=document.id,
                original_filename=document.original_filename,
                content_type=document.content_type,
                size_bytes=document.file_size_bytes,
                extraction_status=document.extraction_status,
            )
            for document in documents
        ],
        result=result,
        provider="Google Gemini",
        model=gemini.model_name(),
    )
