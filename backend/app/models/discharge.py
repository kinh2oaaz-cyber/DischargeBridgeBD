"""Discharge records, source documents and source-linked extractions."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base
from app.models.mixins import JSONType, utcnow

# Record lifecycle: draft → extracted → reviewed → verified (→ archived).
RECORD_STATUS_DRAFT = "draft"
RECORD_STATUS_EXTRACTED = "extracted"
RECORD_STATUS_REVIEWED = "reviewed"
RECORD_STATUS_VERIFIED = "verified"
RECORD_STATUS_ARCHIVED = "archived"
RECORD_STATUSES = (
    RECORD_STATUS_DRAFT,
    RECORD_STATUS_EXTRACTED,
    RECORD_STATUS_REVIEWED,
    RECORD_STATUS_VERIFIED,
    RECORD_STATUS_ARCHIVED,
)

EXTRACTION_SOURCE_AI = "ai"
EXTRACTION_SOURCE_OCR = "ocr"
EXTRACTION_SOURCE_MANUAL = "manual"
EXTRACTION_SOURCE_HYBRID = "hybrid"


class DischargeRecord(Base):
    """One hospital discharge episode for a patient."""

    __tablename__ = "discharge_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    hospital_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    admitted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    discharged_on: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=RECORD_STATUS_DRAFT)
    # Source text manually entered by the user (or produced by OCR) — the input
    # for interpretation when there is no uploaded file.
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    documents: Mapped[list[DischargeDocument]] = relationship(
        back_populates="record", cascade="all, delete-orphan"
    )
    extractions: Mapped[list[ExtractedDischargeData]] = relationship(
        back_populates="record", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','extracted','reviewed','verified','archived')",
            name="ck_discharge_records_status",
        ),
        Index("ix_discharge_records_patient_status", "patient_user_id", "status"),
    )


class DischargeDocument(Base):
    """An uploaded source document (PDF/image), stored outside the web root."""

    __tablename__ = "discharge_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    discharge_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extraction_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending | processing | complete | failed | needs_manual
    extraction_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_engine: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    record: Mapped[DischargeRecord] = relationship(back_populates="documents")

    __table_args__ = (
        CheckConstraint(
            "extraction_status IN ('pending','processing','complete','failed','needs_manual')",
            name="ck_discharge_documents_extraction_status",
        ),
        CheckConstraint("content_type IN ('application/pdf','image/jpeg','image/png')",
                        name="ck_discharge_documents_content_type"),
        Index("ix_discharge_documents_record_created", "discharge_record_id", "created_at"),
    )


class ExtractedDischargeData(Base):
    """One version of structured information extracted from a source.

    Every field here is source-linked: `document_id` points at the uploaded
    file, or `input_kind='manual_text'` means the record's `source_text` was
    used. Nothing in this table is treated as clinically verified until a
    human confirms it (`reviewed_by` / record status).
    """

    __tablename__ = "extracted_discharge_data"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    discharge_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_documents.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    extraction_source: Mapped[str] = mapped_column(String(20), nullable=False, default="ai")
    input_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="manual_text")

    patient_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    hospital_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    discharge_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    diagnosis: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Structured arrays (see app/schemas/extraction.py for the exact shape).
    medications: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    follow_ups: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    investigations: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    instructions: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    warning_signs: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)

    explanation_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_bn: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Uncertainty bookkeeping — never invent what the source did not state.
    missing_fields: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    ambiguous_fields: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    raw_response: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    record: Mapped[DischargeRecord] = relationship(back_populates="extractions")

    __table_args__ = (
        CheckConstraint(
            "extraction_source IN ('ai','ocr','manual','hybrid')",
            name="ck_extracted_discharge_data_source",
        ),
        CheckConstraint("input_kind IN ('document','manual_text')",
                        name="ck_extracted_discharge_data_input_kind"),
        Index("ix_extracted_record_current", "discharge_record_id", "is_current"),
        Index("ix_extracted_record_version", "discharge_record_id", "version"),
    )


class ClinicalReview(Base):
    """Audit trail of human review actions on clinical content.

    AI-generated content always stays distinguishable from clinician-approved
    content: approval is recorded here, never inferred.
    """

    __tablename__ = "clinical_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    changes: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    # Snapshot of who reviewed and which content version they saw.
    reviewer_role: Mapped[str | None] = mapped_column(String(30), nullable=True)
    content_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "target_type IN ('discharge_record','extraction','medication_order','guide','warning_rule')",
            name="ck_clinical_reviews_target_type",
        ),
        CheckConstraint(
            "action IN ('approve','correct','comment','flag','reject')",
            name="ck_clinical_reviews_action",
        ),
        Index("ix_clinical_reviews_target", "target_type", "target_id"),
    )
