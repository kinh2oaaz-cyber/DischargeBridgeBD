"""Emergency QR health card schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

CardField = Literal["name", "blood_group", "emergency_contact", "medications", "discharge", "instructions"]
CARD_FIELD_CHOICES = ("name", "blood_group", "emergency_contact", "medications", "discharge", "instructions")


class EmergencyCardUpdate(BaseModel):
    fields: list[CardField] = Field(default_factory=list, max_length=6)
    instructions: str | None = Field(default=None, max_length=1000)

    @field_validator("fields")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))


class EmergencyCardOut(BaseModel):
    id: uuid.UUID
    is_active: bool
    fields: list[str]
    instructions: str | None = None
    created_at: datetime
    updated_at: datetime
    revoked_at: datetime | None = None
    last_accessed_at: datetime | None = None
    access_count: int
    # Returned once, on creation or regeneration - never on later reads.
    link_token: str | None = None

    model_config = {"from_attributes": True}


class EmergencyContactOut(BaseModel):
    name: str
    phone: str | None = None


class EmergencyMedicationOut(BaseModel):
    name: str
    dosage: str | None = None
    frequency: str | None = None
    times: list[str] = []


class EmergencyDischargeOut(BaseModel):
    hospital_name: str | None = None
    discharged_on: date | None = None
    title: str | None = None


class EmergencyCardPreview(BaseModel):
    name: str | None = None
    blood_group: str | None = None
    emergency_contact: EmergencyContactOut | None = None
    medications: list[EmergencyMedicationOut] = []
    discharge: EmergencyDischargeOut | None = None
    instructions: str | None = None
    sources: dict[str, str] = {}
    disclaimer: str


class EmergencyAccessEventOut(BaseModel):
    id: uuid.UUID
    action: str
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
