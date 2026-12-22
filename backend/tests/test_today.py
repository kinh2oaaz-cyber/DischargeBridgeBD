"""Unified Today aggregation tests (Stage 3, Feature 1)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from tests.helpers import auth, grant_consent, register

FIXED = datetime(2026, 6, 15, 9, 0, tzinfo=timezone.utc)


def _seed_day(client: TestClient, account: dict) -> dict:
    headers = auth(account["token"])
    day = FIXED.date().isoformat()
    order = client.post(
        "/api/v1/medications",
        json={"name": "Napa", "dosage_text": "500 mg", "schedule_times": ["08:00", "20:00"]},
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": f"{day}T08:00:00+00:00", "status": "taken"},
        headers=headers,
    )
    client.post("/api/v1/tasks", json={"title": "Change dressing", "due_date": day}, headers=headers)
    client.post(
        "/api/v1/tasks",
        json={"title": "Collect lab report", "due_date": (FIXED.date() - timedelta(days=2)).isoformat()},
        headers=headers,
    )
    client.post(
        "/api/v1/tasks",
        json={"title": "Later task", "due_date": (FIXED.date() + timedelta(days=5)).isoformat()},
        headers=headers,
    )
    return {"order": order, "day": day}


def test_today_classifies_items(client: TestClient, db):
    from app.services.today import build_today

    account = register(client)
    _seed_day(client, account)

    data = build_today(db, uuid.UUID(account["user"]["id"]), now=FIXED)

    by_title = {}
    for item in data["items"]:
        by_title.setdefault(item["title"], []).append(item)

    morning = next(i for i in by_title["Napa"] if i["slot"] == "08:00")
    evening = next(i for i in by_title["Napa"] if i["slot"] == "20:00")
    assert morning["status"] == "done"
    assert evening["status"] == "pending"  # 20:00 is still in the future at 09:00
    assert by_title["Change dressing"][0]["status"] == "pending"
    assert by_title["Collect lab report"][0]["status"] == "overdue"
    assert "Later task" not in by_title  # not relevant today
    assert by_title["Daily check-in"][0]["status"] == "pending"

    assert data["counts"] == {"done": 1, "pending": 3, "overdue": 1}
    # ordering: overdue first, done last
    statuses = [item["status"] for item in data["items"]]
    assert statuses[0] == "overdue"
    assert statuses[-1] == "done"


def test_today_after_checkin_marks_it_done(client: TestClient, db):
    from app.services.today import build_today

    account = register(client)
    client.post(
        "/api/v1/recovery/checkins",
        json={"overall_feeling": 4},
        headers=auth(account["token"]),
    )
    data = build_today(db, uuid.UUID(account["user"]["id"]))
    checkin = next(item for item in data["items"] if item["kind"] == "checkin")
    assert checkin["status"] == "done"
    assert data["checkin_done"] is True


def test_today_endpoint_and_isolation(client: TestClient):
    patient = register(client)
    other = register(client)
    _seed_day(client, patient)

    own = client.get("/api/v1/today", headers=auth(patient["token"]))
    assert own.status_code == 200
    body = own.json()
    assert {"date", "items", "counts", "warnings", "next_followup", "checkin_done"} <= set(body)

    # another patient cannot ask for this patient's day
    denied = client.get(
        f"/api/v1/today?patient_id={patient['user']['id']}", headers=auth(other["token"])
    )
    assert denied.status_code == 404


def test_caregiver_sees_today_with_consent(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    _seed_day(client, patient)
    url = f"/api/v1/today?patient_id={patient['user']['id']}"

    assert client.get(url, headers=auth(caregiver["token"])).status_code == 404
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 200
