"""Recovery timeline and overview tests (Stage 1, Feature 2)."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.helpers import auth, create_hospital, create_patient, register


def _seed_patient_activity(client: TestClient, account: dict) -> dict:
    headers = auth(account["token"])
    record = client.post(
        "/api/v1/discharges",
        json={"title": "Appendectomy", "hospital_name": "Demo Hospital", "discharged_on": date.today().isoformat()},
        headers=headers,
    ).json()
    client.post(
        "/api/v1/recovery/checkins",
        json={"overall_feeling": 3, "pain_score": 5, "symptoms": [{"symptom_key": "fever", "severity": 4}]},
        headers=headers,
    )
    task = client.post("/api/v1/tasks", json={"title": "Change dressing"}, headers=headers).json()
    client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "done"}, headers=headers)
    client.post(
        "/api/v1/followups",
        json={"scheduled_date": (date.today() + timedelta(days=5)).isoformat(), "purpose": "Wound check"},
        headers=headers,
    )
    order = client.post(
        "/api/v1/medications", json={"name": "Napa", "schedule_times": ["00:00"]}, headers=headers
    ).json()
    client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": f"{date.today().isoformat()}T00:00:00+00:00", "status": "taken"},
        headers=headers,
    )
    return record


def test_timeline_aggregates_real_events(client: TestClient):
    account = register(client)
    _seed_patient_activity(client, account)

    body = client.get("/api/v1/recovery/timeline?page_size=100", headers=auth(account["token"])).json()
    types = {item["type"] for item in body["items"]}
    assert {"discharge.created", "symptom.checkin", "symptom.recorded", "task.created", "task.completed", "appointment.scheduled", "medication.started", "medication.taken"} <= types

    # newest first
    timestamps = [item["at"] for item in body["items"]]
    assert timestamps == sorted(timestamps, reverse=True)
    # no duplicated event ids
    ids = [item["id"] for item in body["items"]]
    assert len(ids) == len(set(ids))
    # every event declares its source
    assert all(item["source"] for item in body["items"])


def test_timeline_filters(client: TestClient):
    account = register(client)
    _seed_patient_activity(client, account)
    headers = auth(account["token"])

    symptoms = client.get("/api/v1/recovery/timeline?categories=symptom", headers=headers).json()
    assert symptoms["items"]
    assert {item["category"] for item in symptoms["items"]} == {"symptom"}

    future = (date.today() + timedelta(days=30)).isoformat()
    empty = client.get(f"/api/v1/recovery/timeline?from={future}", headers=headers).json()
    assert empty["total"] == 0

    assert client.get("/api/v1/recovery/timeline?categories=made-up", headers=headers).status_code == 422


def test_timeline_pagination(client: TestClient):
    account = register(client)
    _seed_patient_activity(client, account)
    headers = auth(account["token"])

    first = client.get("/api/v1/recovery/timeline?page=1&page_size=2", headers=headers).json()
    second = client.get("/api/v1/recovery/timeline?page=2&page_size=2", headers=headers).json()
    assert len(first["items"]) == 2
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert first["total"] == second["total"]


def test_timeline_isolation(client: TestClient):
    owner = register(client)
    other = register(client)
    _seed_patient_activity(client, owner)
    assert client.get("/api/v1/recovery/timeline", headers=auth(other["token"])).json()["total"] == 0


def test_overview_counts_and_milestones(client: TestClient):
    account = register(client)
    _seed_patient_activity(client, account)

    body = client.get("/api/v1/recovery/overview", headers=auth(account["token"])).json()
    assert body["days_since_discharge"] == 0
    assert body["tasks"]["done"] == 1
    assert body["tasks"]["pending"] == 0
    # explicitly task completion, never "recovery"
    assert body["tasks"]["completion"] == 1.0
    assert body["adherence"]["taken"] == 1
    assert len(body["upcoming_followups"]) == 1

    milestones = {item["key"]: item for item in body["milestones"]}
    assert milestones["first-checkin"]["achieved"] is True
    assert milestones["first-checkin"]["at"]
    # no caregiver was connected and no follow-up completed -> honestly false
    assert milestones["caregiver-connected"]["achieved"] is False
    assert milestones["followup-completed"]["achieved"] is False
    assert milestones["care-plan-tasks-completed"]["achieved"] is True


def test_overview_days_since_discharge(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    client.post(
        "/api/v1/discharges",
        json={"title": "Old case", "discharged_on": (date.today() - timedelta(days=10)).isoformat()},
        headers=headers,
    )
    body = client.get("/api/v1/recovery/overview", headers=headers).json()
    assert body["days_since_discharge"] == 10


def test_professional_can_read_timeline(client: TestClient, db):
    hospital = create_hospital(db, "Square")
    patient = create_patient(client, db, hospital_id=hospital)
    from tests.helpers import make_professional

    professional = make_professional(client, db, hospital_id=hospital)
    client.post(
        "/api/v1/recovery/checkins",
        json={"overall_feeling": 3, "discharge_record_id": patient["record_id"]},
        headers=auth(patient["token"]),
    )
    body = client.get(
        f"/api/v1/recovery/timeline?patient_id={patient['user']['id']}",
        headers=auth(professional["token"]),
    )
    assert body.status_code == 200
    assert body.json()["total"] >= 2  # record + check-in

    other = register(client)
    assert (
        client.get(
            f"/api/v1/recovery/timeline?patient_id={patient['user']['id']}", headers=auth(other["token"])
        ).status_code
        == 404
    )
