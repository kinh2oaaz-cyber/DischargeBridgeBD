"""Structured discharge-scanner output (Gemini) with strict validation."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

VerificationStatus = Literal[
    "clear", "needs_review", "missing_information", "conflicting_information", "not_detected"
]


class ScanMedication(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    strength: str | None = Field(default=None, max_length=100)
    dosage: str | None = Field(default=None, max_length=100)
    route: str | None = Field(default=None, max_length=50)
    frequency: str | None = Field(default=None, max_length=100)
    timing: str | None = Field(default=None, max_length=100)
    duration: str | None = Field(default=None, max_length=100)
    special_instructions: str | None = None
    warnings: str | None = None
    source_page: int | None = Field(default=None, ge=1)
    source_text: str | None = None
    verification_status: VerificationStatus = "needs_review"


class ScanFollowUp(BaseModel):
    date: str | None = None
    department: str | None = Field(default=None, max_length=200)
    clinician: str | None = Field(default=None, max_length=200)
    instructions: str | None = None
    source_page: int | None = Field(default=None, ge=1)
    verification_status: VerificationStatus = "needs_review"


class ScanInstruction(BaseModel):
    category: str = Field(default="other", max_length=40)
    instruction: str = Field(min_length=1)
    source_page: int | None = Field(default=None, ge=1)
    verification_status: VerificationStatus = "needs_review"


class ScanWarningSign(BaseModel):
    text: str = Field(min_length=1)
    source_page: int | None = Field(default=None, ge=1)


class ScanUncertainItem(BaseModel):
    field: str = Field(min_length=1, max_length=120)
    extracted_text: str | None = None
    reason_for_uncertainty: str = Field(min_length=1)
    source_page: int | None = Field(default=None, ge=1)


class ScanResult(BaseModel):
    document_type: str | None = None
    language: str | None = None
    page_count: int | None = Field(default=None, ge=1)
    patient_name: str | None = None
    hospital_name: str | None = None
    department: str | None = None
    clinician_name: str | None = None
    admission_date: str | None = None
    discharge_date: str | None = None
    diagnosis: str | None = None
    hospital_course: str | None = None
    medications: list[ScanMedication] = []
    follow_ups: list[ScanFollowUp] = []
    recovery_instructions: list[ScanInstruction] = []
    warning_signs: list[ScanWarningSign] = []
    uncertain_items: list[ScanUncertainItem] = []


class ScanDocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int
    extraction_status: str


class ScanResponse(BaseModel):
    record_id: uuid.UUID
    extraction_id: uuid.UUID
    version: int
    documents: list[ScanDocumentOut]
    result: ScanResult
    provider: str
    model: str
