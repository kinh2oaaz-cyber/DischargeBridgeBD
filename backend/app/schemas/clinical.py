"""Clinical decision-support schemas (DxGPT differential diagnosis)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class DifferentialDiagnosisIn(BaseModel):
    description: str = Field(min_length=10, max_length=5000)
    record_id: uuid.UUID | None = None
    timezone: str = Field(default="Asia/Dhaka", max_length=64)


class DxGPTSuggestion(BaseModel):
    diagnosis: str = Field(min_length=1)
    description: str | None = None
    symptoms_in_common: list[str] = []
    symptoms_not_in_common: list[str] = []


class DifferentialDiagnosisOut(BaseModel):
    suggestions: list[DxGPTSuggestion]
    provider: str
    reviewed: bool = False
    disclaimer: str
    record_id: uuid.UUID | None = None
    generated_at: datetime
