"""Recovery guide library, warning rules and patient warning events."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base
from app.models.mixins import JSONType, utcnow

GUIDE_REVIEW_DRAFT = "draft"
GUIDE_REVIEW_IN_REVIEW = "in_review"
GUIDE_REVIEW_APPROVED = "approved"
GUIDE_REVIEW_RETIRED = "retired"

# Escalation levels (ordered from least to most urgent).
LEVEL_INFO = "info"
LEVEL_CONTACT = "contact_professional"
LEVEL_URGENT = "urgent_medical_evaluation"
LEVEL_EMERGENCY = "emergency"
LEVELS = (LEVEL_INFO, LEVEL_CONTACT, LEVEL_URGENT, LEVEL_EMERGENCY)


class RecoveryGuide(Base):
    """A searchable educational guide.

    General education only — never individual medical advice. Content must be
    clinically reviewed before `review_status='approved'`.
    """

    __tablename__ = "recovery_guides"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(150), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    audience: Mapped[str] = mapped_column(String(40), nullable=False, default="patient")

    title_en: Mapped[str] = mapped_column(String(255), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description_en: Mapped[str] = mapped_column(Text, nullable=False)
    description_bn: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_en: Mapped[str] = mapped_column(Text, nullable=False)
    content_bn: Mapped[str | None] = mapped_column(Text, nullable=True)

    warnings: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=GUIDE_REVIEW_DRAFT, index=True
    )
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    sources: Mapped[list[GuideSource]] = relationship(
        back_populates="guide", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "review_status IN ('draft','in_review','approved','retired')",
            name="ck_recovery_guides_review_status",
        ),
        CheckConstraint("audience IN ('patient','caregiver','professional','general')",
                        name="ck_recovery_guides_audience"),
    )


class GuideSource(Base):
    """A reference supporting a guide's content."""

    __tablename__ = "guide_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guide_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recovery_guides.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str | None] = mapped_column(String(600), nullable=True)
    reference_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    guide: Mapped[RecoveryGuide] = relationship(back_populates="sources")


class WarningRule(Base):
    """A clinician-reviewed warning sign / escalation rule.

    Deterministic rules — the system never depends on an LLM to recognise an
    emergency, and never delays emergency guidance for AI processing.
    """

    __tablename__ = "warning_rules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="general")
    level: Mapped[str] = mapped_column(String(40), nullable=False, index=True)

    title_en: Mapped[str] = mapped_column(String(255), nullable=False)
    title_bn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description_en: Mapped[str] = mapped_column(Text, nullable=False)
    description_bn: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_en: Mapped[str] = mapped_column(Text, nullable=False)
    action_bn: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Deterministic detection pattern (regex, JSON list) used by the safety engine.
    patterns: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    source_reference: Mapped[str | None] = mapped_column(String(600), nullable=True)
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_review")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "level IN ('info','contact_professional','urgent_medical_evaluation','emergency')",
            name="ck_warning_rules_level",
        ),
        CheckConstraint(
            "review_status IN ('draft','in_review','approved','retired')",
            name="ck_warning_rules_review_status",
        ),
    )


class WarningEvent(Base):
    """A warning sign observed/recorded for a patient (from document or user)."""

    __tablename__ = "warning_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="SET NULL"), nullable=True
    )
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warning_rules.id", ondelete="SET NULL"), nullable=True
    )
    level: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="user_reported")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "level IN ('info','contact_professional','urgent_medical_evaluation','emergency')",
            name="ck_warning_events_level",
        ),
        CheckConstraint(
            "status IN ('open','acknowledged','resolved')", name="ck_warning_events_status"
        ),
        CheckConstraint(
            "source IN ('user_reported','document_extracted','system')",
            name="ck_warning_events_source",
        ),
        Index("ix_warning_events_patient_status", "patient_user_id", "status"),
    )
