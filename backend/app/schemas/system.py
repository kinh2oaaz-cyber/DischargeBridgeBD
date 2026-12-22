"""Notification, analytics and administration schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UserOut

# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    body: str | None = None
    severity: str
    channel: str
    delivery_status: str
    read_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UnreadCountOut(BaseModel):
    count: int


class NotificationPreferencesIn(BaseModel):
    medication_reminders: bool | None = None
    followup_reminders: bool | None = None
    care_task_reminders: bool | None = None
    caregiver_updates: bool | None = None
    channel: Literal["in_app", "email"] | None = None


class NotificationPreferencesOut(BaseModel):
    medication_reminders: bool
    followup_reminders: bool
    care_task_reminders: bool
    caregiver_updates: bool
    channel: Literal["in_app", "email"]


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------


class AdherenceSummary(BaseModel):
    expected: int
    taken: int
    rate: float


class FollowUpSummary(BaseModel):
    scheduled: int
    completed: int
    missed: int


class TaskSummary(BaseModel):
    pending: int
    done: int


class ActivityItem(BaseModel):
    date: date
    type: str
    label: str


class PatientAnalyticsOut(BaseModel):
    adherence: AdherenceSummary
    followups: FollowUpSummary
    tasks: TaskSummary
    activity: list[ActivityItem]


class DischargeDayCount(BaseModel):
    date: date
    count: int


class FollowUpCompletion(BaseModel):
    rate: float
    completed: int
    missed: int


class DocumentationGaps(BaseModel):
    needs_review: int
    missing_fields_total: int


class SupportActivity(BaseModel):
    records: int
    warnings: int
    notifications: int


class HospitalAnalyticsOut(BaseModel):
    discharges: list[DischargeDayCount]
    followup_completion: FollowUpCompletion
    documentation_gaps: DocumentationGaps
    support_activity: SupportActivity


class RoleCounts(BaseModel):
    total: int
    by_role: dict[str, int]


class RecordCounts(BaseModel):
    total: int
    by_status: dict[str, int]


class NotificationCounts(BaseModel):
    pending: int
    sent: int
    not_sent: int
    read: int
    unread: int


class OverviewOut(BaseModel):
    users: RoleCounts
    records: RecordCounts
    extractions_needing_review: int
    guides_by_status: dict[str, int]
    warnings_by_status: dict[str, int]
    notifications: NotificationCounts


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    locale: str
    is_active: bool
    email_verified: bool
    hospital_id: uuid.UUID | None = None
    created_at: datetime
    last_login_at: datetime | None = None

    model_config = {"from_attributes": True}


class AdminUserUpdate(BaseModel):
    role: Literal["patient", "caregiver", "professional", "hospital_admin", "system_admin"] | None = None
    is_active: bool | None = None
    email_verified: bool | None = None
    hospital_id: uuid.UUID | None = None


class HospitalCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    district: str | None = Field(default=None, max_length=100)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    hospital_type: Literal["government", "private", "ngou", "military", "other"] = "private"


class HospitalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    district: str | None = Field(default=None, max_length=100)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    hospital_type: Literal["government", "private", "ngou", "military", "other"] | None = None


class HospitalOut(BaseModel):
    id: uuid.UUID
    name: str
    district: str | None = None
    address: str | None = None
    phone: str | None = None
    hospital_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditActor(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: str


class AuditLogOut(BaseModel):
    id: uuid.UUID
    action: str
    actor: AuditActor | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    ip_address: str | None = None
    created_at: datetime


class SettingOut(BaseModel):
    key: str
    value: Any = None
    description: str | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class SettingUpdate(BaseModel):
    value: Any = None
    description: str | None = Field(default=None, max_length=500)


class ProfessionalVerifyIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)


class ProfessionalVerifyOut(BaseModel):
    user: UserOut
    professional_profile: dict


class ClinicalQueueItem(BaseModel):
    kind: Literal["extraction", "guide"]
    id: uuid.UUID
    title: str
    status: str
    record_id: uuid.UUID | None = None
    patient_name: str | None = None
    discharged_on: date | None = None
    hospital_name: str | None = None
    created_at: datetime


class NotificationStatsOut(BaseModel):
    by_status: dict[str, int]
    by_type: dict[str, int]
