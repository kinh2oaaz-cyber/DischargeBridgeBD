"""Interpretation pipeline: source text -> validated extraction version.

Order (see docs/API.md):
  text (PDF/OCR/manual) -> injection scan -> AI or deterministic fallback
  -> strict validation -> uncertainty + deterministic safety checks
  -> explanations -> persist a new version (human confirmation still required)

The AI is never trusted blindly: its output must satisfy the Pydantic schema
exactly, or it is retried once and then discarded in favour of the fallback.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    EXTRACTION_SOURCE_AI,
    EXTRACTION_SOURCE_MANUAL,
    EXTRACTION_SOURCE_OCR,
    DischargeRecord,
    ExtractedDischargeData,
    User,
    utcnow,
)
from app.schemas.extraction import ExtractionContent
from app.services.extraction import fallback, groq_client, safety

PROMPT_VERSION = "extraction_v1"
_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


def _load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / f"{name}.txt").read_text(encoding="utf-8")


def _valid_iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _ai_extract(text: str) -> tuple[ExtractionContent | None, list[str]]:
    """Ask the AI, validate strictly, retry once on invalid output.

    Returns (content, ambiguous_notes); content is None when the output could
    not be validated twice - the caller then uses the deterministic fallback.
    Raises AIProviderError subclasses for transport/authorisation failures.
    """
    system_prompt = _load_prompt("extraction_v1")
    user_prompt = (
        safety.wrap_source(text)
        + "\n\nReturn only the JSON object described in your instructions."
    )
    notes: list[str] = []

    for attempt in range(2):
        payload = groq_client.complete_json(system_prompt, user_prompt)
        try:
            content = ExtractionContent.model_validate(payload)
            return content, notes
        except ValidationError as exc:
            bad = sorted({".".join(str(part) for part in error["loc"]) for error in exc.errors()})
            notes.append(f"ai_output_invalid ({', '.join(bad[:5])})")
            if attempt == 0:
                user_prompt += (
                    "\n\nYour previous answer did not match the required JSON shape. "
                    "Return the same JSON object with every key present and correct types."
                )
    return None, notes


def _postprocess(
    content: ExtractionContent,
    *,
    injection_hits: list[str],
    ai_notes: list[str],
) -> tuple[ExtractionContent, list[str], list[str], safety.SafetyReport]:
    ambiguous: list[str] = list(ai_notes)

    if content.discharge_date and not _valid_iso(content.discharge_date):
        ambiguous.append(f"discharge_date ('{content.discharge_date}' is not a calendar date)")
        content.discharge_date = None

    for index, follow_up in enumerate(content.follow_ups):
        if follow_up.date and not _valid_iso(follow_up.date):
            ambiguous.append(f"follow_ups[{index}].date ('{follow_up.date}')")
            follow_up.date = None

    report = safety.check_extraction(content, injection_hits=injection_hits)
    ambiguous.extend(report.flags)

    missing: list[str] = []
    for field in ("patient_name", "hospital_name", "discharge_date", "diagnosis"):
        if not getattr(content, field):
            missing.append(field)
    if not content.medications:
        missing.append("medications")
    if not content.follow_ups:
        missing.append("follow_ups")
    if not content.instructions:
        missing.append("instructions")

    if not content.explanation_en:
        content.explanation_en = fallback.explain(content)
    # explanation_bn is only ever produced by the AI: never invent Bangla text.

    return content, missing, list(dict.fromkeys(ambiguous)), report


def run_extraction(
    db: Session,
    *,
    record: DischargeRecord,
    document_id=None,
    text: str,
    input_kind: str,
    text_engine: str | None,
    user: User,
) -> ExtractedDischargeData:
    """Run one interpretation and persist it as a new current version."""
    text = (text or "").strip()
    truncated = text[: settings.AI_MAX_INPUT_CHARS]

    injection_hits = safety.scan_injection(truncated)
    ai_notes: list[str] = []
    used_ai = False

    if groq_client.is_configured():
        content, ai_notes = _ai_extract(truncated)
        if content is not None:
            used_ai = True
        else:
            content = fallback.extract(truncated)
    else:
        content = fallback.extract(truncated)

    content, missing, ambiguous, _report = _postprocess(
        content, injection_hits=injection_hits, ai_notes=ai_notes
    )

    if used_ai:
        extraction_source = EXTRACTION_SOURCE_AI
    elif text_engine == "tesseract":
        extraction_source = EXTRACTION_SOURCE_OCR
    else:
        extraction_source = EXTRACTION_SOURCE_MANUAL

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

    row = ExtractedDischargeData(
        discharge_record_id=record.id,
        document_id=document_id,
        version=max_version + 1,
        is_current=True,
        extraction_source=extraction_source,
        input_kind=input_kind,
        patient_name=content.patient_name,
        hospital_name=content.hospital_name,
        discharge_date=date.fromisoformat(content.discharge_date) if content.discharge_date else None,
        diagnosis=content.diagnosis,
        medications=[item.model_dump() for item in content.medications],
        follow_ups=[item.model_dump() for item in content.follow_ups],
        investigations=[item.model_dump() for item in content.investigations],
        instructions=[item.model_dump() for item in content.instructions],
        warning_signs=[item.model_dump() for item in content.warning_signs],
        explanation_en=content.explanation_en,
        explanation_bn=content.explanation_bn,
        missing_fields=missing,
        ambiguous_fields=ambiguous,
        # Human confirmation is always required before anything becomes a plan.
        needs_review=True,
        model_used=groq_client.model_name() if used_ai else "deterministic-fallback",
        prompt_version=PROMPT_VERSION,
        raw_response=content.model_dump(),
        created_by=user.id,
    )
    db.add(row)
    db.flush()

    if record.status == "draft":
        record.status = "extracted"
    record.updated_at = utcnow()
    db.flush()
    return row
