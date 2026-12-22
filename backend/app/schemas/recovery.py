"""Recovery check-in, wound observation and timeline schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class SymptomIn(BaseModel):
    symptom_key: str | None = Field(default=None, max_length=60)
    custom_text: str | None = Field(default=None, max_length=500)
    severity: int = Field(default=5, ge=1, le=10)
    started_at: datetime | None = None
    trend: Literal["improving", "unchanged", "worsening"] = "unchanged"
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _identified(self):
        if not self.symptom_key and not (self.custom_text or "").strip():
            raise ValueError("Choose a symptom or describe it")
        return self


class CheckInCreate(BaseModel):
    discharge_record_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    overall_feeling: int = Field(ge=1, le=5)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    pain_location: str | None = Field(default=None, max_length=200)
    pain_trend: Literal["improving", "unchanged", "worsening"] | None = None
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    appetite: int | None = Field(default=None, ge=1, le=5)
    mobility: int | None = Field(default=None, ge=1, le=5)
    temperature_c: float | None = Field(default=None, ge=30, le=45)
    systolic: int | None = Field(default=None, ge=50, le=260)
    diastolic: int | None = Field(default=None, ge=30, le=200)
    blood_glucose: float | None = Field(default=None, ge=10, le=800)
    oxygen_saturation: int | None = Field(default=None, ge=50, le=100)
    notes: str | None = Field(default=None, max_length=4000)
    symptoms: list[SymptomIn] = Field(default=[], max_length=20)

    @model_validator(mode="after")
    def _paired(self):
        if (self.systolic is None) != (self.diastolic is None):
            raise ValueError("Enter both blood pressure numbers or neither")
        if self.systolic is not None and self.diastolic is not None and self.diastolic >= self.systolic:
            raise ValueError("The bottom blood pressure number must be lower than the top one")
        return self


class CheckInUpdate(BaseModel):
    overall_feeling: int | None = Field(default=None, ge=1, le=5)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    pain_location: str | None = Field(default=None, max_length=200)
    pain_trend: Literal["improving", "unchanged", "worsening"] | None = None
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    appetite: int | None = Field(default=None, ge=1, le=5)
    mobility: int | None = Field(default=None, ge=1, le=5)
    temperature_c: float | None = Field(default=None, ge=30, le=45)
    systolic: int | None = Field(default=None, ge=50, le=260)
    diastolic: int | None = Field(default=None, ge=30, le=200)
    blood_glucose: float | None = Field(default=None, ge=10, le=800)
    oxygen_saturation: int | None = Field(default=None, ge=50, le=100)
    notes: str | None = Field(default=None, max_length=4000)


class SymptomOut(BaseModel):
    id: uuid.UUID
    symptom_key: str | None = None
    label_en: str | None = None
    label_bn: str | None = None
    custom_text: str | None = None
    severity: int
    started_at: datetime | None = None
    trend: str
    notes: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class WarningSummaryOut(BaseModel):
    matches: list[dict] = []
    emergency: bool = False
    unreviewed: bool = False
    events_created: int = 0
    disclaimer: str


class CheckInItemOut(BaseModel):
    id: uuid.UUID
    patient_user_id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    overall_feeling: int
    pain_score: int | None = None
    pain_location: str | None = None
    pain_trend: str | None = None
    sleep_quality: int | None = None
    appetite: int | None = None
    mobility: int | None = None
    temperature_c: float | None = None
    systolic: int | None = None
    diastolic: int | None = None
    blood_glucose: float | None = None
    oxygen_saturation: int | None = None
    notes: str | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CheckInOut(BaseModel):
    checkin: CheckInItemOut
    symptoms: list[SymptomOut]
    warning: WarningSummaryOut
    pain_label: dict | None = None


class WoundOut(BaseModel):
    id: uuid.UUID
    patient_user_id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    observed_at: datetime
    notes: str | None = None
    redness: bool
    swelling: bool
    fluid_discharge: bool
    bleeding: bool
    appearance_change: bool
    has_photo: bool
    created_by: uuid.UUID | None = None
    created_at: datetime
    warning: WarningSummaryOut


class SymptomCatalogueItem(BaseModel):
    key: str
    en: str
    bn: str


class PainScaleStep(BaseModel):
    key: str
    min: int
    max: int


class CatalogueOut(BaseModel):
    symptoms: list[SymptomCatalogueItem]
    pain_scale: list[PainScaleStep]


class TimelineEventOut(BaseModel):
    id: str
    category: str
    type: str
    at: datetime
    status: str | None = None
    title: str
    description: str | None = None
    source: str
    details: dict = {}


class TimelinePageOut(BaseModel):
    items: list[TimelineEventOut]
    total: int
    page: int
    page_size: int
    categories: list[str]


class FollowUpBrief(BaseModel):
    id: str
    date: str
    time: str | None = None
    purpose: str | None = None
    doctor: str | None = None


class RecentCheckInBrief(BaseModel):
    id: str
    at: str
    overall_feeling: int
    pain_score: int | None = None


class MilestoneOut(BaseModel):
    key: str
    achieved: bool
    at: str | None = None


class OverviewTasksOut(BaseModel):
    pending: int
    done: int
    completion: float


class OverviewAdherenceOut(BaseModel):
    expected: int
    taken: int
    rate: float


class OverviewOut(BaseModel):
    days_since_discharge: int | None = None
    discharged_on: str | None = None
    tasks: OverviewTasksOut
    upcoming_followups: list[FollowUpBrief]
    adherence: OverviewAdherenceOut
    recent_checkins: list[RecentCheckInBrief]
    outstanding: int
    milestones: list[MilestoneOut]
