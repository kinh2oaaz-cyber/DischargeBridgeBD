"""Notification and reminder tests (Module J)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Notification
from tests.helpers import auth, make_admin, register


def _add_notification(db, user_id, *, type="system", title="Hello", read=False, channel="in_app", delivery="sent"):
    from app.models import Notification, utcnow
    row = Notification(
        user_id=user_id,
        type=type,
        title=title,
        body="Body",
        severity="info",
        channel=channel,
        delivery_status=delivery,
        read_at=utcnow() if read else None,
    )
    db.add(row)
    db.commit()
    return row


def test_list_and_isolation(client: TestClient, db):
    import uuid

    account = register(client)
    other = register(client)
    _add_notification(db, uuid.UUID(account["user"]["id"]), title="Mine")
    _add_notification(db, uuid.UUID(other["user"]["id"]), title="Theirs")

    listed = client.get("/api/v1/notifications", headers=auth(account["token"])).json()
    assert listed["total"] == 1
    assert listed["items"][0]["title"] == "Mine"

    # reading someone else's notification is a 404
    theirs = client.get("/api/v1/notifications", headers=auth(other["token"])).json()["items"][0]
    assert (
        client.post(f"/api/v1/notifications/{theirs['id']}/read", headers=auth(account["token"])).status_code
        == 404
    )


def test_unread_count_read_and_read_all(client: TestClient, db):
    import uuid

    account = register(client)
    user_id = uuid.UUID(account["user"]["id"])
    first = _add_notification(db, user_id)
    _add_notification(db, user_id)
    headers = auth(account["token"])

    assert client.get("/api/v1/notifications/unread-count", headers=headers).json() == {"count": 2}

    read = client.post(f"/api/v1/notifications/{first.id}/read", headers=headers)
    assert read.status_code == 200
    assert read.json()["read_at"] is not None
    # idempotent
    assert client.post(f"/api/v1/notifications/{first.id}/read", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json() == {"count": 1}

    assert client.post("/api/v1/notifications/read-all", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json() == {"count": 0}

    unread_only = client.get("/api/v1/notifications?unread=true", headers=headers).json()
    assert unread_only["total"] == 0


def test_preferences_round_trip(client: TestClient):
    account = register(client)
    headers = auth(account["token"])

    defaults = client.get("/api/v1/notifications/preferences", headers=headers).json()
    assert defaults == {
        "medication_reminders": True,
        "followup_reminders": True,
        "care_task_reminders": True,
        "caregiver_updates": True,
        "channel": "in_app",
    }

    updated = client.put(
        "/api/v1/notifications/preferences",
        json={"medication_reminders": False, "channel": "email"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["medication_reminders"] is False
    assert updated.json()["channel"] == "email"

    invalid = client.put(
        "/api/v1/notifications/preferences", json={"channel": "sms"}, headers=headers
    )
    assert invalid.status_code == 422


def _medication_due_now(client: TestClient, account: dict) -> dict:
    now = datetime.now(timezone.utc)
    slot = now.strftime("%H:%M")
    resp = client.post(
        "/api/v1/medications",
        json={"name": "Metformin", "dosage_text": "500 mg", "schedule_times": [slot]},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_reminders_are_created_once(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    _medication_due_now(client, patient)

    # only admins (or the scheduler) can trigger the run
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(patient["token"])).status_code == 403

    first = client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"]))
    assert first.status_code == 200
    assert first.json()["created"] == 1

    # running again in the same minute creates nothing
    second = client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"]))
    assert second.json()["created"] == 0

    rows = db.execute(select(Notification)).scalars().all()
    assert len(rows) == 1
    assert rows[0].delivery_status == "sent"  # in-app: the row is the delivery
    assert rows[0].type == "medication_reminder"


def test_reminders_respect_preferences_and_smtp_honesty(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    headers = auth(patient["token"])
    _medication_due_now(client, patient)

    # email channel without SMTP configured: never claimed as sent
    client.put("/api/v1/notifications/preferences", json={"channel": "email"}, headers=headers)
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 1
    row = db.execute(select(Notification)).scalars().one()
    assert row.channel == "email"
    assert row.delivery_status == "not_sent"


def test_reminders_skipped_when_disabled_or_logged(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    headers = auth(patient["token"])
    order = _medication_due_now(client, patient)

    # log the slot -> nothing due
    slot = datetime.now(timezone.utc).strftime("%H:%M")
    today = date.today().isoformat()
    client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": f"{today}T{slot}:00+00:00", "status": "taken"},
        headers=headers,
    )
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 0

    # a second order with reminders disabled
    client.put("/api/v1/notifications/preferences", json={"medication_reminders": False}, headers=headers)
    _medication_due_now(client, patient)
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 0


def test_followup_reminder_deduped(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    resp = client.post(
        "/api/v1/followups",
        json={"scheduled_date": tomorrow, "doctor_name": "Dr. Karim"},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 201

    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 1
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 0


def test_care_task_deadline_and_overdue_reminders(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    headers = auth(patient["token"])

    overdue = client.post(
        "/api/v1/tasks",
        json={"title": "Collect report", "due_date": (date.today() - timedelta(days=2)).isoformat()},
        headers=headers,
    ).json()
    client.post(
        "/api/v1/tasks",
        json={"title": "Buy gauze", "due_date": date.today().isoformat()},
        headers=headers,
    )
    client.post(
        "/api/v1/tasks",
        json={"title": "Later task", "due_date": (date.today() + timedelta(days=10)).isoformat()},
        headers=headers,
    )

    first = client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()
    assert first["created"] == 2  # overdue + due soon, never the far-future one

    second = client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()
    assert second["created"] == 0

    rows = db.execute(select(Notification)).scalars().all()
    overdue_rows = [row for row in rows if (row.data or {}).get("kind") == "overdue"]
    assert len(overdue_rows) == 1
    assert overdue_rows[0].data["task_id"] == overdue["id"]
    assert "overdue" in overdue_rows[0].title.lower()

    # a done task stops generating reminders
    client.post(f"/api/v1/tasks/{overdue['id']}/status", json={"status": "done"}, headers=headers)
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 0


def test_care_task_reminders_respect_preferences(client: TestClient, db):
    patient = register(client)
    admin = make_admin(client, db)
    headers = auth(patient["token"])
    client.put(
        "/api/v1/notifications/preferences",
        json={"care_task_reminders": False},
        headers=headers,
    )
    client.post(
        "/api/v1/tasks",
        json={"title": "Overdue task", "due_date": (date.today() - timedelta(days=1)).isoformat()},
        headers=headers,
    )
    assert client.post("/api/v1/notifications/reminders/run", headers=auth(admin["token"])).json()["created"] == 0

