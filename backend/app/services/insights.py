"""Personalised recovery insights.

Deterministic observations from the patient's own recorded data. They describe
*reported* history only: never a clinical improvement, a diagnosis, a
prediction or a statement that treatment can stop.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CareTask, MedicationLog, SymptomCheckIn, SymptomEntry

MIN_CHECKINS_FOR_TREND = 3


def _insight(key: str, severity: str, params: dict | None = None) -> dict:
    """Structured observation - the frontend owns the wording (EN/BN)."""
    return {"key": key, "severity": severity, "params": params or {}}


def build_insights(
    db: Session,
    patient_user_id: uuid.UUID,
    *,
    days: int = 30,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)

    checkins = (
        db.execute(
            select(SymptomCheckIn)
            .where(
                SymptomCheckIn.patient_user_id == patient_user_id,
                SymptomCheckIn.created_at >= since,
            )
            .order_by(SymptomCheckIn.created_at.asc())
        )
        .scalars()
        .all()
    )
    symptoms = (
        db.execute(
            select(SymptomEntry).where(
                SymptomEntry.patient_user_id == patient_user_id,
                SymptomEntry.created_at >= since,
            )
        )
        .scalars()
        .all()
    )
    tasks = (
        db.execute(
            select(CareTask).where(
                CareTask.patient_user_id == patient_user_id,
                CareTask.created_at >= since,
            )
        )
        .scalars()
        .all()
    )
    logs = (
        db.execute(
            select(MedicationLog).where(
                MedicationLog.patient_user_id == patient_user_id,
                MedicationLog.scheduled_for >= since,
            )
        )
        .scalars()
        .all()
    )

    observations: list[dict] = []
    pain_values = [checkin.pain_score for checkin in checkins if checkin.pain_score is not None]

    if len(checkins) < MIN_CHECKINS_FOR_TREND:
        observations.append(
            _insight(
                "insufficient_checkins",
                "info",
                {"recorded": len(checkins), "needed": MIN_CHECKINS_FOR_TREND, "days": days},
            )
        )
    else:
        observations.append(_insight("checkin_count", "info", {"count": len(checkins), "days": days}))

    if len(pain_values) >= MIN_CHECKINS_FOR_TREND:
        if len(pain_values) >= 6:
            first = sum(pain_values[:3]) / 3
            last = sum(pain_values[-3:]) / 3
        else:
            middle = len(pain_values) // 2
            first = sum(pain_values[:middle]) / middle
            last = sum(pain_values[middle:]) / (len(pain_values) - middle)
        change = round(last - first, 1)
        if change <= -1:
            key = "pain_decreased"
        elif change >= 1:
            key = "pain_increased"
        else:
            key = "pain_stable"
        observations.append(
            _insight(key, "attention" if key == "pain_increased" else "info", {"change": abs(change)})
        )
    elif pain_values:
        observations.append(_insight("pain_not_enough", "info", {"count": len(pain_values)}))

    # Repeated symptoms (by catalogue label or custom text).
    counts: dict[str, int] = {}
    for symptom in symptoms:
        label = symptom.label_en or symptom.custom_text
        if label:
            counts[label] = counts.get(label, 0) + 1
    repeated = sorted(
        ({"label": label, "count": count} for label, count in counts.items() if count >= 2),
        key=lambda item: item["count"],
        reverse=True,
    )[:5]
    if repeated:
        observations.append(_insight("repeated_symptoms", "attention", {"symptoms": repeated}))

    done = sum(1 for task in tasks if task.status == "done")
    total = len(tasks)
    if total:
        observations.append(
            _insight("tasks_progress", "info", {"done": done, "total": total})
        )

    taken = sum(1 for log in logs if log.status == "taken")
    skipped = sum(1 for log in logs if log.status == "skipped")
    missed = sum(1 for log in logs if log.status == "missed")
    if logs:
        observations.append(
            _insight("medicine_activity", "info", {"taken": taken, "skipped": skipped, "missed": missed})
        )

    last_checkin = checkins[-1].created_at if checkins else None
    if last_checkin is None:
        observations.append(_insight("no_recent_checkins", "info"))
    else:
        days_ago = (now.date() - last_checkin.date()).days
        if days_ago >= 3:
            observations.append(_insight("checkin_gap", "attention", {"days": days_ago}))

    return {
        "days": days,
        "from": since.date().isoformat(),
        "to": now.date().isoformat(),
        "counts": {
            "checkins": len(checkins),
            "symptoms": len(symptoms),
            "tasks": total,
            "medicine_logs": len(logs),
        },
        "observations": observations,
        # Always present: these are reported numbers, not medical conclusions.
        "disclaimer_key": "insights.disclaimer",
    }
