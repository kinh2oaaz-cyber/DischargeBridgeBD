"""Medication schedule generation and adherence math.

Time convention: schedule times are wall-clock times stored as `time`, and
log `scheduled_for` values are timezone-aware timestamps. Slots are materialised
as UTC instants (naive dates/times are interpreted as UTC) so the arithmetic is
consistent everywhere; the UI localises for display.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MedicationLog, MedicationOrder

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MAX_SLOTS_PER_ORDER = 6


def parse_time(value: str) -> time:
    """Parse 'HH:MM' into a time. Raises ValueError when invalid."""
    if not TIME_RE.match(value):
        raise ValueError(f"'{value}' is not a valid time (expected HH:MM)")
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def slot_label(slot: time) -> str:
    """Human label for a time of day."""
    hour = slot.hour
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 21:
        return "Evening"
    return "Night"


def slot_instant(day: date, slot: time) -> datetime:
    """UTC instant of a schedule slot on a given day."""
    return datetime(day.year, day.month, day.day, slot.hour, slot.minute, tzinfo=timezone.utc)


def as_utc(value: datetime) -> datetime:
    """Normalise a datetime to UTC (naive values are treated as UTC)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def order_active_on(order: MedicationOrder, day: date) -> bool:
    if order.start_date is not None and day < order.start_date:
        return False
    if order.end_date is not None and day > order.end_date:
        return False
    return True


def day_slots(
    db: Session, orders: list[MedicationOrder], day: date
) -> list[dict]:
    """Materialise the day's slots with their logs (or None)."""
    order_ids = [order.id for order in orders]
    logs: dict[tuple[uuid.UUID, datetime], MedicationLog] = {}
    if order_ids:
        start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        rows = db.execute(
            select(MedicationLog).where(
                MedicationLog.order_id.in_(order_ids),
                MedicationLog.scheduled_for >= start,
                MedicationLog.scheduled_for < end,
            )
        ).scalars()
        logs = {(row.order_id, as_utc(row.scheduled_for)): row for row in rows}

    slots = []
    for order in orders:
        if order.status != "active" or not order_active_on(order, day):
            continue
        for schedule in order.schedules:
            if not schedule.is_active:
                continue
            instant = slot_instant(day, schedule.time_of_day)
            slots.append(
                {
                    "order_id": order.id,
                    "name": order.name,
                    "dosage_text": order.dosage_text,
                    "slot_time": schedule.time_of_day.strftime("%H:%M"),
                    "slot_label": schedule.label or slot_label(schedule.time_of_day),
                    "log": logs.get((order.id, instant)),
                }
            )
    slots.sort(key=lambda slot: (slot["slot_time"], slot["name"].lower()))
    return slots


def adherence(db: Session, orders: list[MedicationOrder], days: int,
              today: date | None = None) -> dict:
    """Count due slots against recorded logs over the last `days` days."""
    today = today or datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)
    now = datetime.now(timezone.utc)

    order_ids = [order.id for order in orders if order.schedules]
    logs: dict[tuple[uuid.UUID, datetime], str] = {}
    if order_ids:
        rows = db.execute(
            select(MedicationLog.order_id, MedicationLog.scheduled_for, MedicationLog.status).where(
                MedicationLog.order_id.in_(order_ids),
                MedicationLog.scheduled_for >= datetime(first.year, first.month, first.day, tzinfo=timezone.utc),
            )
        ).all()
        logs = {(row[0], as_utc(row[1])): row[2] for row in rows}

    expected = taken = skipped = missed = unlogged = 0
    by_day = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        day_expected = day_taken = 0
        for order in orders:
            if not order.schedules or not order_active_on(order, day):
                continue
            for schedule in order.schedules:
                if not schedule.is_active:
                    continue
                instant = slot_instant(day, schedule.time_of_day)
                if instant > now:
                    continue  # not due yet
                day_expected += 1
                status = logs.get((order.id, instant))
                if status == "taken":
                    day_taken += 1
                    taken += 1
                elif status == "skipped":
                    skipped += 1
                elif status == "missed":
                    missed += 1
                else:
                    unlogged += 1
        expected += day_expected
        by_day.append({"date": day.isoformat(), "expected": day_expected, "taken": day_taken})

    return {
        "expected": expected,
        "taken": taken,
        "skipped": skipped,
        "missed": missed,
        "unlogged": unlogged,
        "rate": round(taken / max(expected, 1), 4),
        "by_day": by_day,
    }
