"""Patient assistant domain logic (DxGPT-backed).

- Builds a *minimised* patient context (only confirmed records).
- Screens AI answers for unsafe treatment advice before they are shown.
- The deterministic warning engine always runs first and never waits for AI.
"""

from __future__ import annotations

import re
import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CareTask,
    DischargeRecord,
    ExtractedDischargeData,
    FollowUpAppointment,
    MedicationOrder,
    SymptomCheckIn,
    User,
)

MAX_CONTEXT_CHARS = 1500

SAFE_FALLBACK = {
    "en": (
        "I can't safely answer that. Please contact your hospital or doctor. "
        "If this is an emergency, call 999 immediately."
    ),
    "bn": (
        "এটি নিরাপদে উত্তর দেওয়া আমার পক্ষে সম্ভব নয়। অনুগ্রহ করে হাসপাতাল বা চিকিৎসকের সাথে যোগাযোগ করুন। "
        "জরুরি হলে এখনই ৯৯৯-এ কল করুন।"
    ),
}

EMERGENCY_MESSAGE = {
    "en": (
        "This may be an emergency. Call 999 now or go to the nearest emergency department. "
        "Do not wait for the assistant."
    ),
    "bn": (
        "এটি জরুরি অবস্থা হতে পারে। এখনই ৯৯৯-এ কল করুন বা নিকটতম জরুরি বিভাগে যান। অ্যাসিস্ট্যান্টের উত্তরের জন্য অপেক্ষা করবেন না।"
    ),
}

UNAVAILABLE_MESSAGE = {
    "en": (
        "The AI assistant is not available right now. Please contact your hospital or doctor. "
        "If this is an emergency, call 999."
    ),
    "bn": (
        "AI অ্যাসিস্ট্যান্ট এখন উপলব্ধ নয়। হাসপাতাল বা চিকিৎসকের সাথে যোগাযোগ করুন। জরুরি হলে ৯৯৯-এ কল করুন।"
    ),
}

# Patterns that make an AI answer unsafe to present as medical guidance.
UNSAFE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(stop|discontinue|quit)\b[^.]{0,40}\b(medicine|medication|tablet|drug|dose|taking)\b", "treatment-change"),
    (r"\b(double|triple|increase)\b[^.]{0,30}\b(dose|dosage|mg)\b", "dose-increase"),
    (r"\b(decrease|reduce|lower)\b[^.]{0,30}\b(dose|dosage)\b", "dose-decrease"),
    (r"\b(start|begin)\s+taking\b[^.]{0,30}\b\d+\s*(mg|ml)\b", "new-medication"),
    (r"\byou (are|seem|should be) (safe|fine|okay|ok)\b", "false-reassurance"),
    (r"\bno need (to|for) (see|call|go|visit)\b", "false-reassurance"),
    (r"\byou (definitely )?have\b[^.]{0,40}\b(disease|syndrome|cancer|infection)\b", "certain-diagnosis"),
]


def screen_answer(answer: str) -> list[str]:
    """Return safety flag names for an AI answer (empty when safe)."""
    lowered = (answer or "").lower()
    flags = []
    for pattern, label in UNSAFE_PATTERNS:
        if re.search(pattern, lowered):
            flags.append(label)
    return flags


_MEDICATION_TOPIC = re.compile(
    r"\b(medicine|medicines|medication|tablet|tablets|dose|dosage|mg|ml|prescription|"
    r"ওষুধ|ডোজ|ট্যাবলেট)\b",
    re.IGNORECASE,
)


def mentions_medication(answer: str) -> bool:
    """Whether an answer touches medicines (so it should be verified)."""
    return bool(_MEDICATION_TOPIC.search(answer or ""))


def build_patient_context(db: Session, patient_id: uuid.UUID) -> str:
    """A short, minimised context of confirmed data for this patient only."""
    lines: list[str] = []

    record = db.execute(
        select(DischargeRecord)
        .where(
            DischargeRecord.patient_user_id == patient_id,
            DischargeRecord.deleted_at.is_(None),
        )
        .order_by(DischargeRecord.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if record is not None:
        extraction = db.execute(
            select(ExtractedDischargeData).where(
                ExtractedDischargeData.discharge_record_id == record.id,
                ExtractedDischargeData.is_current.is_(True),
            )
        ).scalar_one_or_none()
        parts = [f"Recent discharge: {record.title or 'discharge'}"]
        if record.hospital_name:
            parts.append(f"hospital {record.hospital_name}")
        if record.discharged_on:
            parts.append(f"discharged {record.discharged_on.isoformat()}")
        lines.append("- " + ", ".join(parts))
        if extraction is not None and extraction.diagnosis:
            lines.append(f"- Document diagnosis (as written): {extraction.diagnosis[:300]}")

    orders = (
        db.execute(
            select(MedicationOrder)
            .where(
                MedicationOrder.patient_user_id == patient_id,
                MedicationOrder.status == "active",
                MedicationOrder.deleted_at.is_(None),
            )
            .limit(20)
        )
        .scalars()
        .all()
    )
    if orders:
        meds = "; ".join(
            " ".join(
                filter(
                    None,
                    [
                        order.name,
                        order.dosage_text,
                        order.frequency_text,
                        ", ".join(
                            schedule.time_of_day.strftime("%H:%M")
                            for schedule in order.schedules
                            if schedule.is_active
                        )
                        or None,
                    ],
                )
            )
            for order in orders
        )
        lines.append(f"- Active medicines: {meds[:600]}")

    appointment = db.execute(
        select(FollowUpAppointment)
        .where(
            FollowUpAppointment.patient_user_id == patient_id,
            FollowUpAppointment.status.in_(("scheduled", "rescheduled")),
            FollowUpAppointment.scheduled_date >= date.today(),
            FollowUpAppointment.deleted_at.is_(None),
        )
        .order_by(FollowUpAppointment.scheduled_date.asc())
        .limit(1)
    ).scalar_one_or_none()
    if appointment is not None:
        lines.append(
            f"- Next follow-up: {appointment.scheduled_date.isoformat()}"
            + (f" {appointment.scheduled_time.strftime('%H:%M')}" if appointment.scheduled_time else "")
            + (f" ({appointment.purpose})" if appointment.purpose else "")
        )

    pending = db.execute(
        select(CareTask).where(
            CareTask.patient_user_id == patient_id,
            CareTask.status.in_(("pending", "assigned", "in_progress")),
        )
    ).scalars().all()
    if pending:
        lines.append(f"- Pending care tasks: {len(pending)}")

    checkin = db.execute(
        select(SymptomCheckIn)
        .where(SymptomCheckIn.patient_user_id == patient_id)
        .order_by(SymptomCheckIn.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if checkin is not None:
        lines.append(
            f"- Latest check-in: feeling {checkin.overall_feeling}/5"
            + (f", pain {checkin.pain_score}/10" if checkin.pain_score is not None else "")
        )

    context = "\n".join(lines)
    return context[:MAX_CONTEXT_CHARS]


def build_question(context: str, question: str, history: list[tuple[str, str]] | None = None) -> str:
    """Compose the description sent to DxGPT: minimal context, recent turns, question."""
    parts: list[str] = []
    if context:
        parts.append(
            "Patient context from their DischargeBridge records (use only if relevant; do not repeat it):\n"
            + context
        )
    if history:
        recent = "\n".join(f"{role}: {text[:300]}" for role, text in history[-4:])
        parts.append(f"Recent conversation:\n{recent}")
    parts.append(f"Patient question (answer in their language):\n{question}")
    parts.append(
        "Rules: you are an information assistant, not a doctor. Never change, start or stop a medicine, "
        "never give a new dose, and never say the patient is safe. If the question needs urgent care, tell "
        "them to contact their hospital or call 999."
    )
    return "\n\n".join(parts)[:4000]


def user_display_name(db: Session, user_id: uuid.UUID) -> str:
    user = db.get(User, user_id)
    return user.full_name if user else "Patient"
