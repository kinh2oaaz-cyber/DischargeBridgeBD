"""Recovery tracking: symptom check-ins, symptom entries and wound observations.

Patient-reported data only. Nothing here is a diagnosis, and no score is ever
presented as a clinical assessment.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.core.database import Base
from app.models.mixins import JSONType, utcnow

PAIN_TRENDS = ("improving", "unchanged", "worsening")

SYMPTOM_TREND_IMPROVING = "improving"
SYMPTOM_TREND_UNCHANGED = "unchanged"
SYMPTOM_TREND_WORSENING = "worsening"


class SymptomCheckIn(Base):
    """One daily recovery check-in by (or on behalf of) a patient."""

    __tablename__ = "symptom_checkins"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="SET NULL"), nullable=True
    )
    # 1 = much worse, 3 = about the same, 5 = much better (patient's own feeling).
    overall_feeling: Mapped[int] = mapped_column(Integer, nullable=False)
    pain_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    pain_trend: Mapped[str | None] = mapped_column(String(20), nullable=True)
    sleep_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    appetite: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mobility: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Numeric(4, 1), nullable=True)
    systolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diastolic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blood_glucose: Mapped[float | None] = mapped_column(Numeric(5, 1), nullable=True)
    oxygen_saturation: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint("overall_feeling BETWEEN 1 AND 5", name="ck_checkin_feeling"),
        CheckConstraint("pain_score IS NULL OR pain_score BETWEEN 0 AND 10", name="ck_checkin_pain"),
        CheckConstraint("sleep_quality IS NULL OR sleep_quality BETWEEN 1 AND 5", name="ck_checkin_sleep"),
        CheckConstraint("appetite IS NULL OR appetite BETWEEN 1 AND 5", name="ck_checkin_appetite"),
        CheckConstraint("mobility IS NULL OR mobility BETWEEN 1 AND 5", name="ck_checkin_mobility"),
        CheckConstraint(
            "temperature_c IS NULL OR temperature_c BETWEEN 30 AND 45", name="ck_checkin_temperature"
        ),
        CheckConstraint("systolic IS NULL OR systolic BETWEEN 50 AND 260", name="ck_checkin_systolic"),
        CheckConstraint("diastolic IS NULL OR diastolic BETWEEN 30 AND 200", name="ck_checkin_diastolic"),
        CheckConstraint(
            "blood_glucose IS NULL OR blood_glucose BETWEEN 10 AND 800", name="ck_checkin_glucose"
        ),
        CheckConstraint(
            "oxygen_saturation IS NULL OR oxygen_saturation BETWEEN 50 AND 100",
            name="ck_checkin_spo2",
        ),
        CheckConstraint(
            "pain_trend IS NULL OR pain_trend IN ('improving','unchanged','worsening')",
            name="ck_checkin_pain_trend",
        ),
        Index("ix_checkins_patient_created", "patient_user_id", "created_at"),
    )


class SymptomEntry(Base):
    """One symptom recorded inside a check-in (or on its own)."""

    __tablename__ = "symptom_entries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    checkin_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("symptom_checkins.id", ondelete="CASCADE"), nullable=True, index=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    symptom_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    label_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    label_bn: Mapped[str | None] = mapped_column(String(200), nullable=True)
    custom_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    severity: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trend: Mapped[str] = mapped_column(String(20), nullable=False, default="unchanged")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint("severity BETWEEN 1 AND 10", name="ck_symptom_severity"),
        CheckConstraint("trend IN ('improving','unchanged','worsening')", name="ck_symptom_trend"),
        CheckConstraint(
            "symptom_key IS NOT NULL OR custom_text IS NOT NULL", name="ck_symptom_identified"
        ),
        Index("ix_symptoms_patient_created", "patient_user_id", "created_at"),
    )


class WoundObservation(Base):
    """Patient-reported wound observation, optionally with a photo.

    The flags are what the patient reports - they are never turned into an
    infection diagnosis by the system.
    """

    __tablename__ = "wound_observations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="SET NULL"), nullable=True
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    redness: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    swelling: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fluid_discharge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bleeding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    appearance_change: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    photo_content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    photo_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    photo_original_filename: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_wounds_patient_observed", "patient_user_id", "observed_at"),)


class AssistantConversation(Base):
    """A patient's chat with the DxGPT-powered assistant."""

    __tablename__ = "assistant_conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    locale: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (Index("ix_conversations_user_updated", "user_id", "updated_at"),)


class AssistantMessage(Base):
    """One message in an assistant conversation (user or assistant)."""

    __tablename__ = "assistant_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sources: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    safety_flags: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("role IN ('user','assistant')", name="ck_assistant_message_role"),
        CheckConstraint(
            "status IN ('ok','fallback','emergency','error')", name="ck_assistant_message_status"
        ),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )


class EmergencyCard(Base):
    """A patient's emergency QR card.

    The QR encodes only a high-entropy token; the token is stored as a hash and
    resolves to a minimal, patient-selected read-only view.
    """

    __tablename__ = "emergency_cards"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    fields: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    access_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EmergencyCardAccess(Base):
    """Access/administration events for an emergency card."""

    __tablename__ = "emergency_card_access_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    card_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("emergency_cards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "action IN ('create','view','regenerate','revoke','update')", name="ck_emergency_access_action"
        ),
        Index("ix_emergency_access_card_created", "card_id", "created_at"),
    )
