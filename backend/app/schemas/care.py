"""Medication, follow-up and care-task schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# ---------------------------------------------------------------------------
# Medications
# ---------------------------------------------------------------------------

OrderStatus = Literal["active", "completed", "stopped", "cancelled"]
LogStatus = Literal["taken", "skipped", "missed", "pending"]
ReasonCode = Literal["forgot", "unavailable", "unwell", "unclear_instructions", "intentional", "other"]


def _validate_schedule_times(value: list[str] | None) -> list[str] | None:
    if value is None:
        return value
    if len(value) > 6:
        raise ValueError("At most 6 daily times are supported")
    from app.services.schedule import parse_time

    seen = []
    for item in value:
        parse_time(item)  # raises ValueError with a clear message
        if item not in seen:
            seen.append(item)
    return seen


class MedicationCreate(BaseModel):
    discharge_record_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    generic_name: str | None = Field(default=None, max_length=200)
    dosage_text: str | None = Field(default=None, max_length=200)
    frequency_text: str | None = Field(default=None, max_length=200)
    times_per_day: int | None = Field(default=None, ge=1, le=12)
    route: str | None = Field(default=None, max_length=50)
    start_date: date | None = None
    end_date: date | None = None
    duration_text: str | None = Field(default=None, max_length=200)
    special_instructions: str | None = None
    schedule_times: list[str] | None = None
    source: Literal["document", "manual", "correction"] = "manual"

    @field_validator("schedule_times")
    @classmethod
    def _times(cls, value):  # noqa: ANN001
        return _validate_schedule_times(value)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Medicine name is required")
        return value

    @model_validator(mode="after")
    def _dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date cannot be before the start date")
        return self


class MedicationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    generic_name: str | None = Field(default=None, max_length=200)
    dosage_text: str | None = Field(default=None, max_length=200)
    frequency_text: str | None = Field(default=None, max_length=200)
    times_per_day: int | None = Field(default=None, ge=1, le=12)
    route: str | None = Field(default=None, max_length=50)
    start_date: date | None = None
    end_date: date | None = None
    duration_text: str | None = Field(default=None, max_length=200)
    special_instructions: str | None = None
    schedule_times: list[str] | None = None

    @field_validator("schedule_times")
    @classmethod
    def _times(cls, value):  # noqa: ANN001
        return _validate_schedule_times(value)


class StopMedicationIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class MedicationScheduleOut(BaseModel):
    id: uuid.UUID
    time_of_day: time
    label: str | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class MedicationOrderOut(BaseModel):
    id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    name: str
    generic_name: str | None = None
    generic_name_verified: bool
    dosage_text: str | None = None
    frequency_text: str | None = None
    times_per_day: int | None = None
    route: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    duration_text: str | None = None
    special_instructions: str | None = None
    source: str
    status: str
    confirmed_by: uuid.UUID | None = None
    stopped_at: datetime | None = None
    stop_reason: str | None = None
    created_at: datetime
    schedules: list[MedicationScheduleOut] = []

    model_config = {"from_attributes": True}


class MedicationLogIn(BaseModel):
    scheduled_for: datetime
    status: LogStatus
    note: str | None = Field(default=None, max_length=500)
    reason: ReasonCode | None = None

    @model_validator(mode="after")
    def _reason_matches_status(self):
        if self.reason is not None and self.status == "taken":
            raise ValueError("A reason is only recorded for a skipped or missed dose")
        return self


class MedicationLogCorrectionIn(BaseModel):
    status: LogStatus | None = None
    note: str | None = Field(default=None, max_length=500)
    reason: ReasonCode | None = None


class MedicationLogOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    patient_user_id: uuid.UUID
    scheduled_for: datetime
    status: str
    reason: str | None = None
    taken_at: datetime | None = None
    note: str | None = None
    recorded_by: uuid.UUID | None = None

    model_config = {"from_attributes": True}


class MedicationHistoryItem(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    medicine_name: str
    scheduled_for: datetime
    status: str
    reason: str | None = None
    note: str | None = None
    taken_at: datetime | None = None
    recorded_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ScheduleSlotOut(BaseModel):
    order_id: uuid.UUID
    name: str
    dosage_text: str | None = None
    slot_time: str
    slot_label: str
    log: MedicationLogOut | None = None


class DayCount(BaseModel):
    date: str
    expected: int
    taken: int


class AdherenceOut(BaseModel):
    expected: int
    taken: int
    skipped: int
    missed: int
    unlogged: int
    rate: float
    by_day: list[DayCount]


# ---------------------------------------------------------------------------
# Follow-ups
# ---------------------------------------------------------------------------

FollowUpStatus = Literal["scheduled", "completed", "missed", "rescheduled", "cancelled"]


class Investigation(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    when: str | None = Field(default=None, max_length=100)
    prep: str | None = Field(default=None, max_length=300)


class FollowUpCreate(BaseModel):
    discharge_record_id: uuid.UUID | None = None
    scheduled_date: date
    scheduled_time: time | None = None
    hospital_name: str | None = Field(default=None, max_length=255)
    doctor_name: str | None = Field(default=None, max_length=200)
    purpose: str | None = None
    investigations: list[Investigation] = []
    notes: str | None = None


class FollowUpUpdate(BaseModel):
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    hospital_name: str | None = Field(default=None, max_length=255)
    doctor_name: str | None = Field(default=None, max_length=200)
    purpose: str | None = None
    investigations: list[Investigation] | None = None
    notes: str | None = None


class FollowUpStatusIn(BaseModel):
    status: Literal["completed", "missed", "cancelled", "scheduled"]
    notes: str | None = Field(default=None, max_length=1000)


class FollowUpRescheduleIn(BaseModel):
    scheduled_date: date
    scheduled_time: time | None = None
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("scheduled_date")
    @classmethod
    def _not_past(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("The new date cannot be in the past")
        return value


class FollowUpOut(BaseModel):
    id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    patient_user_id: uuid.UUID
    scheduled_date: date
    scheduled_time: time | None = None
    hospital_name: str | None = None
    doctor_name: str | None = None
    purpose: str | None = None
    investigations: list = []
    notes: str | None = None
    status: str
    completed_at: datetime | None = None
    rescheduled_from_id: uuid.UUID | None = None
    reschedule_reason: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Care tasks
# ---------------------------------------------------------------------------

TaskType = Literal["wound_care", "investigation", "diet", "activity", "medication_education", "other"]
TaskStatus = Literal["pending", "assigned", "in_progress", "done", "missed", "cancelled"]


class CareTaskCreate(BaseModel):
    discharge_record_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    task_type: TaskType = "other"
    due_date: date | None = None


class CareTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    task_type: TaskType | None = None
    due_date: date | None = None


class CareTaskStatusIn(BaseModel):
    status: TaskStatus


class CareTaskOut(BaseModel):
    id: uuid.UUID
    discharge_record_id: uuid.UUID | None = None
    patient_user_id: uuid.UUID
    title: str
    description: str | None = None
    task_type: str
    due_date: date | None = None
    status: str
    completed_by: uuid.UUID | None = None
    completed_at: datetime | None = None
    assigned_to_user_id: uuid.UUID | None = None
    assigned_at: datetime | None = None
    accepted_at: datetime | None = None
    priority: str = "normal"
    completion_note: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskAssignIn(BaseModel):
    caregiver_user_id: uuid.UUID
    priority: Literal["low", "normal", "high"] = "normal"
    note: str | None = Field(default=None, max_length=500)


class TaskCompleteIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class CareTaskEventOut(BaseModel):
    id: uuid.UUID
    action: str
    from_status: str | None = None
    to_status: str | None = None
    detail: dict | None = None
    actor_user_id: uuid.UUID | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
