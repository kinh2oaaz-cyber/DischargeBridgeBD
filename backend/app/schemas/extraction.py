"""Structured extraction content - the shape the AI (or fallback) must produce.

Every field is optional on purpose: a source that does not state something must
leave it empty rather than guess. The pipeline validates this model before any
extraction is stored.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ExtractedMedicationItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dosage: str | None = Field(default=None, max_length=200)
    frequency: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=200)
    instructions: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_span: str | None = None


class ExtractedFollowUpItem(BaseModel):
    date: str | None = None  # explicit calendar date only (YYYY-MM-DD)
    time: str | None = None
    hospital: str | None = Field(default=None, max_length=255)
    doctor: str | None = Field(default=None, max_length=200)
    purpose: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)

    @field_validator("date")
    @classmethod
    def _iso_or_none(cls, value: str | None) -> str | None:
        # Anything that is not an explicit ISO date is dropped by the pipeline
        # (and flagged as ambiguous) - relative phrases are never turned into dates.
        return value


class ExtractedInvestigationItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    when: str | None = Field(default=None, max_length=100)
    prep: str | None = Field(default=None, max_length=300)
    confidence: float | None = Field(default=None, ge=0, le=1)


class ExtractedInstructionItem(BaseModel):
    text: str = Field(min_length=1)
    confidence: float | None = Field(default=None, ge=0, le=1)


class ExtractedWarningSignItem(BaseModel):
    text: str = Field(min_length=1)
    level: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class ExtractionContent(BaseModel):
    """What can be read from a discharge source."""

    patient_name: str | None = Field(default=None, max_length=200)
    hospital_name: str | None = Field(default=None, max_length=255)
    discharge_date: str | None = None
    diagnosis: str | None = None
    medications: list[ExtractedMedicationItem] = []
    follow_ups: list[ExtractedFollowUpItem] = []
    investigations: list[ExtractedInvestigationItem] = []
    instructions: list[ExtractedInstructionItem] = []
    warning_signs: list[ExtractedWarningSignItem] = []
    explanation_en: str | None = None
    explanation_bn: str | None = None
