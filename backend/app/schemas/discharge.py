"""Discharge record, document and extraction API schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.extraction import (
    ExtractedFollowUpItem,
    ExtractedInstructionItem,
    ExtractedInvestigationItem,
    ExtractedMedicationItem,
    ExtractedWarningSignItem,
)

# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


class RecordCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    hospital_name: str | None = Field(default=None, max_length=255)
    admitted_on: date | None = None
    discharged_on: date | None = None
    source_text: str | None = None
    notes: str | None = None
    # Caregiver/professional callers must say whose record this is.
    patient_id: uuid.UUID | None = None


class RecordUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    hospital_name: str | None = Field(default=None, max_length=255)
    admitted_on: date | None = None
    discharged_on: date | None = None
    notes: str | None = None


class RecordOut(BaseModel):
    id: uuid.UUID
    patient_user_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    hospital_name: str | None = None
    title: str | None = None
    admitted_on: date | None = None
    discharged_on: date | None = None
    source_text: str | None = None
    notes: str | None = None
    status: str
    verified_by: uuid.UUID | None = None
    verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RecordSummaryItem(BaseModel):
    id: uuid.UUID
    title: str | None = None
    hospital_name: str | None = None
    discharged_on: date | None = None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


class DocumentOut(BaseModel):
    id: uuid.UUID
    discharge_record_id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int = Field(validation_alias="file_size_bytes")
    sha256: str
    ocr_engine: str | None = None
    extraction_status: str
    uploaded_by: uuid.UUID | None = None
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


class ExtractionOut(BaseModel):
    id: uuid.UUID
    version: int
    is_current: bool
    extraction_source: str
    input_kind: str
    patient_name: str | None = None
    hospital_name: str | None = None
    discharge_date: date | None = None
    diagnosis: str | None = None
    medications: list[ExtractedMedicationItem] = []
    follow_ups: list[ExtractedFollowUpItem] = []
    investigations: list[ExtractedInvestigationItem] = []
    instructions: list[ExtractedInstructionItem] = []
    warning_signs: list[ExtractedWarningSignItem] = []
    explanation_en: str | None = None
    explanation_bn: str | None = None
    missing_fields: list[str] = []
    ambiguous_fields: list[str] = []
    needs_review: bool
    model_used: str | None = None
    prompt_version: str | None = None
    created_by: uuid.UUID | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ExtractionUpdate(BaseModel):
    """Manual correction - only fields that were sent are changed."""

    patient_name: str | None = None
    hospital_name: str | None = None
    discharge_date: date | None = None
    diagnosis: str | None = None
    medications: list[ExtractedMedicationItem] | None = None
    follow_ups: list[ExtractedFollowUpItem] | None = None
    investigations: list[ExtractedInvestigationItem] | None = None
    instructions: list[ExtractedInstructionItem] | None = None
    warning_signs: list[ExtractedWarningSignItem] | None = None
    explanation_en: str | None = None
    explanation_bn: str | None = None


class InterpretIn(BaseModel):
    document_id: uuid.UUID | None = None


class ConfirmResult(BaseModel):
    detail: str
    created: dict[str, int]


class RecordDetailOut(BaseModel):
    record: RecordOut
    documents: list[DocumentOut]
    extraction: ExtractionOut | None = None
    medication_orders: list[dict] = []
    follow_ups: list[dict] = []
    care_tasks: list[dict] = []
    warning_events: list[dict] = []


class SummaryOut(BaseModel):
    record: RecordOut
    patient: dict
    diagnosis: str | None = None
    medications: list[dict] = []
    follow_ups: list[dict] = []
    care_tasks: list[dict] = []
    warnings: list[dict] = []
    explanation_en: str | None = None
    explanation_bn: str | None = None
    disclaimer: str
    generated_at: datetime


class ExtractionListFilter(BaseModel):
    status: Literal[
        "draft", "extracted", "reviewed", "verified", "archived"
    ] | None = None
