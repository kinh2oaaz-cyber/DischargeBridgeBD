"""Profile, preference and caregiver-consent schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.auth import UserOut

# ---------------------------------------------------------------------------
# Profiles & preferences
# ---------------------------------------------------------------------------

SEX_VALUES = ("male", "female", "other")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")


class PatientProfileOut(BaseModel):
    user_id: uuid.UUID
    date_of_birth: date | None = None
    sex: str | None = None
    blood_group: str | None = None
    address: str | None = None
    district: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    primary_language: str

    model_config = {"from_attributes": True}


class ProfessionalProfileOut(BaseModel):
    user_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    designation: str | None = None
    department: str | None = None
    license_number: str | None = None
    is_verified: bool
    verified_at: datetime | None = None

    model_config = {"from_attributes": True}


class ProfileOut(BaseModel):
    user: UserOut
    patient_profile: PatientProfileOut | None = None
    professional_profile: ProfessionalProfileOut | None = None


class PatientProfileUpdate(BaseModel):
    date_of_birth: date | None = None
    sex: Literal["male", "female", "other"] | None = None
    blood_group: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    address: str | None = Field(default=None, max_length=500)
    district: str | None = Field(default=None, max_length=100)
    emergency_contact_name: str | None = Field(default=None, max_length=200)
    emergency_contact_phone: str | None = Field(default=None, max_length=30)
    primary_language: Literal["en", "bn"] | None = None

    @field_validator("date_of_birth")
    @classmethod
    def _not_future(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return value


class ProfessionalProfileUpdate(BaseModel):
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)


class ProfileUpdate(BaseModel):
    """Union body for PUT /users/me/profile.

    Which fields are accepted depends on the caller's role; the endpoint
    rejects fields that do not apply instead of silently ignoring them.
    """

    # patient
    date_of_birth: date | None = None
    sex: Literal["male", "female", "other"] | None = None
    blood_group: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    address: str | None = Field(default=None, max_length=500)
    district: str | None = Field(default=None, max_length=100)
    emergency_contact_name: str | None = Field(default=None, max_length=200)
    emergency_contact_phone: str | None = Field(default=None, max_length=30)
    primary_language: Literal["en", "bn"] | None = None
    # professional
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)

    @field_validator("date_of_birth")
    @classmethod
    def _not_future(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return value


class PreferencesOut(BaseModel):
    notification_prefs: dict
    ui_prefs: dict


class PreferencesUpdate(BaseModel):
    notification_prefs: dict | None = None
    ui_prefs: dict | None = None


# ---------------------------------------------------------------------------
# Caregiver consent
# ---------------------------------------------------------------------------

ConsentScope = Literal["discharges", "medications", "followups", "tasks", "guides"]


class ConsentCreate(BaseModel):
    caregiver_email: EmailStr
    scopes: list[ConsentScope]
    note: str | None = Field(default=None, max_length=500)

    @field_validator("scopes")
    @classmethod
    def _non_empty_unique(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("Choose at least one scope")
        # preserve order, drop duplicates
        return list(dict.fromkeys(value))

    @field_validator("caregiver_email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ConsentPerson(BaseModel):
    id: uuid.UUID
    full_name: str


class ConsentOut(BaseModel):
    id: uuid.UUID
    patient: ConsentPerson
    caregiver: ConsentPerson
    scopes: list[str]
    status: str
    note: str | None = None
    granted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class AccessLogActor(BaseModel):
    id: uuid.UUID
    full_name: str
    role: str


class AccessLogEntry(BaseModel):
    id: uuid.UUID
    action: str
    actor: AccessLogActor | None = None
    resource: str | None = None
    ip_address: str | None = None
    created_at: datetime


class AccessLogPage(BaseModel):
    items: list[AccessLogEntry]
    total: int
    page: int
    page_size: int
