"""Recovery guide and warning-sign schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ReviewStatus = Literal["draft", "in_review", "approved", "retired"]
Audience = Literal["patient", "caregiver", "professional", "general"]
WarningLevel = Literal["info", "contact_professional", "urgent_medical_evaluation", "emergency"]

# ---------------------------------------------------------------------------
# Guides
# ---------------------------------------------------------------------------


class GuideSourceIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str | None = Field(default=None, max_length=600)
    reference_text: str | None = None


class GuideSourceOut(GuideSourceIn):
    id: uuid.UUID

    model_config = {"from_attributes": True}


class GuideCreate(BaseModel):
    slug: str = Field(min_length=3, max_length=150, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    category: str = Field(min_length=1, max_length=80)
    audience: Audience = "patient"
    title_en: str = Field(min_length=1, max_length=255)
    title_bn: str | None = Field(default=None, max_length=255)
    description_en: str = Field(min_length=1)
    description_bn: str | None = None
    content_en: str = Field(min_length=1)
    content_bn: str | None = None
    warnings: list[str] = []
    sources: list[GuideSourceIn] = []


class GuideUpdate(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=80)
    audience: Audience | None = None
    title_en: str | None = Field(default=None, min_length=1, max_length=255)
    title_bn: str | None = Field(default=None, max_length=255)
    description_en: str | None = None
    description_bn: str | None = None
    content_en: str | None = None
    content_bn: str | None = None
    warnings: list[str] | None = None
    sources: list[GuideSourceIn] | None = None


class GuideSummaryOut(BaseModel):
    slug: str
    category: str
    audience: str
    title_en: str
    title_bn: str | None = None
    description_en: str
    description_bn: str | None = None
    review_status: str
    last_reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}


class GuideOut(GuideSummaryOut):
    id: uuid.UUID
    content_en: str
    content_bn: str | None = None
    warnings: list = []
    sources: list[GuideSourceOut] = []
    reviewed_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class GuideCategoryOut(BaseModel):
    category: str
    count: int


class GuideReviewIn(BaseModel):
    action: Literal["approve", "reject", "comment", "retire"]
    comment: str | None = Field(default=None, max_length=2000)


class ReviewHistoryItem(BaseModel):
    id: uuid.UUID
    action: str
    comment: str | None = None
    reviewer_user_id: uuid.UUID | None = None
    reviewer_role: str | None = None
    content_version: int | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Warning rules / evaluation / events
# ---------------------------------------------------------------------------


class WarningRuleOut(BaseModel):
    code: str
    category: str
    level: str
    title_en: str
    title_bn: str | None = None
    description_en: str
    description_bn: str | None = None
    action_en: str
    action_bn: str | None = None
    source_reference: str | None = None
    review_status: str | None = None
    approved_at: datetime | None = None

    model_config = {"from_attributes": True}


class WarningRuleReviewIn(BaseModel):
    action: Literal["approve", "reject", "comment", "retire"]
    comment: str | None = Field(default=None, max_length=2000)


class WarningMatchOut(WarningRuleOut):
    reviewed: bool = True


class WarningEvaluateIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Describe the symptoms first")
        return value


class WarningEvaluateOut(BaseModel):
    matches: list[WarningMatchOut]
    emergency: bool
    unreviewed: bool = False
    disclaimer: str


class EmergencyGuidanceOut(BaseModel):
    level: str
    title_en: str
    title_bn: str
    body_en: str
    body_bn: str
    source_reference: str


class WarningEventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    level: WarningLevel = "info"
    source: Literal["user_reported", "document_extracted", "system"] = "user_reported"
    discharge_record_id: uuid.UUID | None = None


class WarningEventResolveIn(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)


class WarningEventOut(BaseModel):
    id: uuid.UUID
    patient_user_id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    level: str
    source: str
    status: str
    acknowledged_by: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    resolved_by: uuid.UUID | None = None
    resolved_at: datetime | None = None
    notes: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
