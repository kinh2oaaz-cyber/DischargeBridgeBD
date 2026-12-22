"""Medication orders/schedules/logs, follow-up appointments and care tasks.

Key safety invariant: a `MedicationOrder` is the doctor's prescription as
documented. AI never creates, edits or stops orders — only humans do, and
every change is audited. `MedicationLog` records user activity separately.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base
from app.models.mixins import JSONType, utcnow

ORDER_STATUS_ACTIVE = "active"
ORDER_STATUS_COMPLETED = "completed"
ORDER_STATUS_STOPPED = "stopped"
ORDER_STATUS_CANCELLED = "cancelled"

LOG_STATUS_TAKEN = "taken"
LOG_STATUS_SKIPPED = "skipped"
LOG_STATUS_MISSED = "missed"
LOG_STATUS_PENDING = "pending"

FOLLOWUP_SCHEDULED = "scheduled"
FOLLOWUP_COMPLETED = "completed"
FOLLOWUP_MISSED = "missed"
FOLLOWUP_RESCHEDULED = "rescheduled"
FOLLOWUP_CANCELLED = "cancelled"

TASK_PENDING = "pending"
TASK_DONE = "done"
TASK_MISSED = "missed"
TASK_CANCELLED = "cancelled"


class MedicationOrder(Base):
    """A prescribed medication, transcribed from a discharge document or
    entered/confirmed by an authorized human."""

    __tablename__ = "medication_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    generic_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    generic_name_verified: Mapped[bool] = mapped_column(
        "generic_name_verified", default=False, nullable=False
    )
    dosage_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    frequency_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    times_per_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    route: Mapped[str | None] = mapped_column(String(50), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    duration_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    special_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Where this order came from — never confused with user adherence.
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=ORDER_STATUS_ACTIVE)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    schedules: Mapped[list[MedicationSchedule]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('active','completed','stopped','cancelled')",
            name="ck_medication_orders_status",
        ),
        CheckConstraint("source IN ('document','manual','correction')",
                        name="ck_medication_orders_source"),
        Index("ix_medication_orders_patient_status", "patient_user_id", "status"),
    )


class MedicationSchedule(Base):
    """A recurring administration time slot generated from an order."""

    __tablename__ = "medication_schedules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("medication_orders.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    time_of_day: Mapped[time] = mapped_column(Time, nullable=False)
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column("is_active", default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    order: Mapped[MedicationOrder] = relationship(back_populates="schedules")

    __table_args__ = (Index("ix_medication_schedules_order_time", "order_id", "time_of_day"),)


class MedicationLog(Base):
    """A patient's/caregiver's medication activity for one scheduled slot.

    Distinguishes prescription (MedicationOrder) from what actually happened.
    """

    __tablename__ = "medication_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("medication_orders.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("medication_schedules.id", ondelete="SET NULL"), nullable=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=LOG_STATUS_PENDING)
    # Why a scheduled dose was skipped/missed (patient-chosen, optional).
    reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('taken','skipped','missed','pending')",
            name="ck_medication_logs_status",
        ),
        CheckConstraint(
            "reason IS NULL OR reason IN ('forgot','unavailable','unwell','unclear_instructions','intentional','other')",
            name="ck_medication_logs_reason",
        ),
        UniqueConstraint("order_id", "scheduled_for", name="uq_medication_logs_order_slot"),
        Index("ix_medication_logs_patient_scheduled", "patient_user_id", "scheduled_for"),
    )


class FollowUpAppointment(Base):
    """A follow-up appointment as documented — never invented by the system."""

    __tablename__ = "follow_up_appointments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True
    )
    hospital_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    doctor_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    scheduled_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    investigations: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=FOLLOWUP_SCHEDULED)
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("follow_up_appointments.id", ondelete="SET NULL"), nullable=True
    )
    reschedule_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled','completed','missed','rescheduled','cancelled')",
            name="ck_follow_up_status",
        ),
        Index("ix_follow_up_patient_date", "patient_user_id", "scheduled_date"),
    )


class CareTask(Base):
    """A pending care instruction (wound care, investigation, diet, activity)."""

    __tablename__ = "care_tasks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    discharge_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("discharge_records.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False, default="other")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=TASK_PENDING)
    completed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # --- shared family care (Stage 1) ---
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="normal")
    completion_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','assigned','in_progress','done','missed','cancelled')",
            name="ck_care_tasks_status",
        ),
        CheckConstraint(
            "task_type IN ('wound_care','investigation','diet','activity','medication_education','other')",
            name="ck_care_tasks_type",
        ),
        CheckConstraint("priority IN ('low','normal','high')", name="ck_care_tasks_priority"),
        Index("ix_care_tasks_patient_status", "patient_user_id", "status"),
    )


class CareTaskEvent(Base):
    """History of a shared care task (assignment, acceptance, completion...)."""

    __tablename__ = "care_task_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("care_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_task_events_task_created", "task_id", "created_at"),)
