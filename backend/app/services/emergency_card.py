"""Emergency QR health card domain logic.

The QR code carries only a high-entropy token. The token is stored hashed and
resolves to a minimal, patient-selected, read-only view - never the medical
record itself.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DischargeRecord,
    EmergencyCard,
    MedicationOrder,
    PatientProfile,
    User,
)

DISCLAIMER = (
    "This emergency card is an informational aid shared by the patient. "
    "It is not a medical record and does not replace professional assessment."
)

SOURCE_PATIENT = "patient_reported"
SOURCE_DOCUMENT = "hospital_document"


def card_data(db: Session, patient: User, card: EmergencyCard) -> dict:
    """Only the fields the patient enabled, and only data that actually exists."""
    enabled = set(card.fields or [])
    profile = db.get(PatientProfile, patient.id)

    data: dict = {"sources": {}}
    if "name" in enabled:
        data["name"] = patient.full_name
        data["sources"]["name"] = SOURCE_PATIENT
    if "blood_group" in enabled and profile and profile.blood_group:
        data["blood_group"] = profile.blood_group
        data["sources"]["blood_group"] = SOURCE_PATIENT
    if "emergency_contact" in enabled and profile and profile.emergency_contact_name:
        data["emergency_contact"] = {
            "name": profile.emergency_contact_name,
            "phone": profile.emergency_contact_phone,
        }
        data["sources"]["emergency_contact"] = SOURCE_PATIENT
    if "medications" in enabled:
        orders = (
            db.execute(
                select(MedicationOrder)
                .where(
                    MedicationOrder.patient_user_id == patient.id,
                    MedicationOrder.status == "active",
                    MedicationOrder.deleted_at.is_(None),
                )
                .order_by(MedicationOrder.created_at.desc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        if orders:
            data["medications"] = [
                {
                    "name": order.name,
                    "dosage": order.dosage_text,
                    "frequency": order.frequency_text,
                    "times": [
                        schedule.time_of_day.strftime("%H:%M")
                        for schedule in order.schedules
                        if schedule.is_active
                    ],
                }
                for order in orders
            ]
            data["sources"]["medications"] = SOURCE_DOCUMENT
    if "discharge" in enabled:
        record = (
            db.execute(
                select(DischargeRecord)
                .where(
                    DischargeRecord.patient_user_id == patient.id,
                    DischargeRecord.deleted_at.is_(None),
                )
                .order_by(DischargeRecord.created_at.desc())
                .limit(1)
            )
            .scalar_one_or_none()
        )
        if record is not None:
            data["discharge"] = {
                "hospital_name": record.hospital_name,
                "discharged_on": record.discharged_on,
                "title": record.title,
            }
            data["sources"]["discharge"] = SOURCE_DOCUMENT
    if "instructions" in enabled and card.instructions:
        data["instructions"] = card.instructions
        data["sources"]["instructions"] = SOURCE_PATIENT

    data["disclaimer"] = DISCLAIMER
    return data


def patient_of_card(db: Session, card: EmergencyCard) -> User | None:
    return db.get(User, card.patient_user_id)


def card_for_user(db: Session, user: User) -> EmergencyCard | None:
    return db.execute(
        select(EmergencyCard).where(EmergencyCard.patient_user_id == user.id)
    ).scalar_one_or_none()


def card_for_token(db: Session, token_hash: str) -> EmergencyCard | None:
    return db.execute(
        select(EmergencyCard).where(EmergencyCard.token_hash == token_hash)
    ).scalar_one_or_none()
