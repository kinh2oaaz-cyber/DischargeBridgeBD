"""AI assistant conversation schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    locale: Literal["en", "bn"] = "en"


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=3000)
    locale: Literal["en", "bn"] | None = None
    patient_id: uuid.UUID | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    provider: str | None = None
    sources: list[dict] = []
    safety_flags: list[str] = []
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str | None = None
    locale: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailOut(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]


class AssistantWarningOut(BaseModel):
    matches: list[dict] = []
    emergency: bool = False
    unreviewed: bool = False
    disclaimer: str


class AssistantReplyOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
    warning: AssistantWarningOut
    provider_available: bool
