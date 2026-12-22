"""Recovery tracking domain logic.

- The symptom catalogue (English + Bangla) used by the frontend.
- Pain-scale labels: a patient-reported score, never a clinical assessment.
- Bridging patient-reported data into the deterministic warning engine, with
  caregiver notifications limited to active consent.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    PatientConsent,
    User,
    WarningEvent,
    WarningRule,
    utcnow,
)
from app.services.audit import record_audit
from app.services.notification_service import notify
from app.services.warning_engine import DISCLAIMER, evaluate_text

# General post-discharge symptoms. Keys are stable API values.
SYMPTOM_CATALOGUE: list[dict] = [
    {"key": "fever", "en": "Fever", "bn": "জ্বর"},
    {"key": "cough", "en": "Cough", "bn": "কাশি"},
    {"key": "breathlessness", "en": "Shortness of breath", "bn": "শ্বাসকষ্ট"},
    {"key": "chest_pain", "en": "Chest pain", "bn": "বুকে ব্যথা"},
    {"key": "pain", "en": "Pain", "bn": "ব্যথা"},
    {"key": "headache", "en": "Headache", "bn": "মাথাব্যথা"},
    {"key": "dizziness", "en": "Dizziness", "bn": "মাথা ঘোরা"},
    {"key": "nausea", "en": "Nausea", "bn": "বমি ভাব"},
    {"key": "vomiting", "en": "Vomiting", "bn": "বমি"},
    {"key": "diarrhoea", "en": "Diarrhoea", "bn": "ডায়রিয়া"},
    {"key": "constipation", "en": "Constipation", "bn": "কোষ্ঠকাঠিন্য"},
    {"key": "loss_of_appetite", "en": "Loss of appetite", "bn": "ক্ষুধা কমে যাওয়া"},
    {"key": "fatigue", "en": "Tiredness", "bn": "দুর্বলতা"},
    {"key": "swelling", "en": "Swelling", "bn": "ফুলে যাওয়া"},
    {"key": "wound_discharge", "en": "Wound discharge", "bn": "ক্ষত থেকে রস"},
    {"key": "wound_redness", "en": "Wound redness", "bn": "ক্ষত লাল হওয়া"},
    {"key": "bleeding", "en": "Bleeding", "bn": "রক্তক্ষরণ"},
    {"key": "rash", "en": "Rash", "bn": "দাগ বা চুলকানি"},
    {"key": "sore_throat", "en": "Sore throat", "bn": "গলা ব্যথা"},
    {"key": "palpitations", "en": "Heart racing", "bn": "বুক ধড়ফড়"},
    {"key": "burning_urine", "en": "Burning when passing urine", "bn": "প্রস্রাবে জ্বালা"},
    {"key": "jaundice", "en": "Yellow eyes or skin", "bn": "চোখ বা ত্বক হলুদ"},
    {"key": "numbness", "en": "Numbness or tingling", "bn": "অবশ বা ঝিনঝিন"},
    {"key": "insomnia", "en": "Trouble sleeping", "bn": "ঘুম না হওয়া"},
]

CATALOGUE_BY_KEY = {item["key"]: item for item in SYMPTOM_CATALOGUE}


def pain_label(score: int | None) -> dict | None:
    """Descriptive label for a 0-10 patient-reported pain score."""
    if score is None:
        return None
    if score == 0:
        return {"key": "none", "tone": "success"}
    if score <= 3:
        return {"key": "mild", "tone": "success"}
    if score <= 6:
        return {"key": "moderate", "tone": "warning"}
    return {"key": "severe", "tone": "danger"}


def checkin_warning_text(checkin, symptoms: list) -> str:
    """Plain text fed to the deterministic warning engine for a check-in."""
    parts: list[str] = []
    if checkin.notes:
        parts.append(checkin.notes)
    if checkin.pain_score is not None and checkin.pain_score >= 7:
        parts.append("severe pain")
    if checkin.temperature_c is not None and float(checkin.temperature_c) >= 38.0:
        parts.append("high fever")
    if checkin.temperature_c is not None and float(checkin.temperature_c) >= 39.0:
        parts.append("fever above 103")
    if checkin.oxygen_saturation is not None and checkin.oxygen_saturation <= 92:
        parts.append("difficulty breathing short of breath")
    if checkin.systolic is not None and (checkin.systolic >= 180 or checkin.systolic <= 90):
        parts.append("blood pressure very abnormal chest pain dizziness")
    for symptom in symptoms:
        label = symptom.label_en or symptom.custom_text or ""
        if label:
            parts.append(label)
    return " ".join(parts)


def _match_out(rule: WarningRule) -> dict:
    return {
        "code": rule.code,
        "level": rule.level,
        "title_en": rule.title_en,
        "title_bn": rule.title_bn,
        "description_en": rule.description_en,
        "description_bn": rule.description_bn,
        "action_en": rule.action_en,
        "action_bn": rule.action_bn,
        "source_reference": rule.source_reference,
        "reviewed": rule.review_status == "approved",
    }


def active_caregiver_ids(db: Session, patient_user_id: uuid.UUID) -> list[uuid.UUID]:
    rows = db.execute(
        select(PatientConsent.caregiver_user_id).where(
            PatientConsent.patient_user_id == patient_user_id,
            PatientConsent.status == "active",
        )
    ).scalars()
    return list(rows)


def record_warning_from_text(
    db: Session,
    *,
    patient_user_id: uuid.UUID,
    discharge_record_id: uuid.UUID | None,
    text: str,
    actor: User,
    request=None,
) -> dict:
    """Run the deterministic engine and persist de-duplicated warning events.

    This never calls an AI provider: the emergency path is independent of any
    model. Caregivers with active consent get an in-app notification.
    """
    matches, unreviewed = evaluate_text(db, text)
    now = utcnow()
    created = 0
    for rule in matches:
        duplicate = db.execute(
            select(WarningEvent.id).where(
                WarningEvent.patient_user_id == patient_user_id,
                WarningEvent.title == rule.title_en,
                WarningEvent.created_at >= now - timedelta(hours=1),
            )
        ).first()
        if duplicate:
            continue
        db.add(
            WarningEvent(
                patient_user_id=patient_user_id,
                discharge_record_id=discharge_record_id,
                rule_id=rule.id,
                level=rule.level,
                title=rule.title_en,
                description=rule.description_en,
                source="system",
                status="open",
                recorded_by=actor.id,
            )
        )
        created += 1

    emergency = any(rule.level == "emergency" for rule in matches)
    if created:
        patient = db.get(User, patient_user_id)
        patient_name = patient.full_name if patient else "A patient"
        for caregiver_id in active_caregiver_ids(db, patient_user_id):
            notify(
                db,
                user_id=caregiver_id,
                type="warning_alert",
                title=f"Warning sign recorded for {patient_name}",
                body=", ".join(rule.title_en for rule in matches)[:400],
                severity="critical" if emergency else "warning",
                title_bn=f"{patient_name}-এর জন্য বিপদচিহ্ন রেকর্ড হয়েছে",
                body_bn=", ".join(rule.title_bn or rule.title_en for rule in matches)[:400],
                data={"patient_user_id": str(patient_user_id)},
            )
        record_audit(
            db,
            action="warning.auto_record",
            user=actor,
            entity_type="patient",
            entity_id=patient_user_id,
            after={"codes": [rule.code for rule in matches], "events": created},
            request=request,
        )

    return {
        "matches": [_match_out(rule) for rule in matches],
        "emergency": emergency,
        "unreviewed": unreviewed,
        "events_created": created,
        "disclaimer": DISCLAIMER,
    }


def local_date(value: datetime) -> str:
    """ISO date in the server's local timezone for display grouping."""
    return value.astimezone(timezone.utc).date().isoformat()
