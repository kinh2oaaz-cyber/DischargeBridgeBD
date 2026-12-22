"""Follow-up appointment and care task tests (Module E)."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.helpers import (
    auth,
    create_hospital,
    create_patient,
    grant_consent,
    make_professional,
    register,
)


def _create_followup(client: TestClient, account: dict, **overrides) -> dict:
    payload = {
        "scheduled_date": (date.today() + timedelta(days=7)).isoformat(),
        "scheduled_time": "10:30:00",
        "hospital_name": "Dhaka Medical College Hospital",
        "doctor_name": "Dr. Rahman",
        "purpose": "Wound check",
        "investigations": [{"name": "CBC", "when": "before visit", "prep": "No fasting needed"}],
        **overrides,
    }
    resp = client.post("/api/v1/followups", json=payload, headers=auth(account["token"]))
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_and_get_followup(client: TestClient):
    account = register(client)
    appointment = _create_followup(client, account)
    assert appointment["status"] == "scheduled"
    assert appointment["investigations"][0]["name"] == "CBC"

    detail = client.get(f"/api/v1/followups/{appointment['id']}", headers=auth(account["token"]))
    assert detail.status_code == 200
    assert detail.json()["doctor_name"] == "Dr. Rahman"


def test_followup_requires_date(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/followups", json={"purpose": "Checkup"}, headers=auth(account["token"])
    )
    assert resp.status_code == 422


def test_followup_isolation(client: TestClient):
    patient = register(client)
    other = register(client)
    appointment = _create_followup(client, patient)
    assert (
        client.get(f"/api/v1/followups/{appointment['id']}", headers=auth(other["token"])).status_code
        == 404
    )
    assert client.get("/api/v1/followups", headers=auth(other["token"])).json()["total"] == 0


def test_status_transitions(client: TestClient):
    account = register(client)
    appointment = _create_followup(client, account)
    headers = auth(account["token"])

    completed = client.post(
        f"/api/v1/followups/{appointment['id']}/status", json={"status": "completed"}, headers=headers
    )
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None

    # correcting a completed appointment back to scheduled is allowed
    corrected = client.post(
        f"/api/v1/followups/{appointment['id']}/status", json={"status": "scheduled"}, headers=headers
    )
    assert corrected.status_code == 200
    assert corrected.json()["completed_at"] is None

    # but rescheduled is not a direct target
    invalid = client.post(
        f"/api/v1/followups/{appointment['id']}/status", json={"status": "rescheduled"}, headers=headers
    )
    assert invalid.status_code == 422  # not part of the request enum


def test_invalid_transition_conflicts(client: TestClient):
    account = register(client)
    appointment = _create_followup(client, account)
    headers = auth(account["token"])
    client.post(f"/api/v1/followups/{appointment['id']}/status", json={"status": "cancelled"}, headers=headers)
    # cancelled can only go back to scheduled, not to completed
    resp = client.post(
        f"/api/v1/followups/{appointment['id']}/status", json={"status": "completed"}, headers=headers
    )
    assert resp.status_code == 409


def test_reschedule_creates_linked_row(client: TestClient):
    account = register(client)
    appointment = _create_followup(client, account)
    headers = auth(account["token"])
    new_date = (date.today() + timedelta(days=14)).isoformat()

    resp = client.post(
        f"/api/v1/followups/{appointment['id']}/reschedule",
        json={"scheduled_date": new_date, "reason": "Doctor unavailable"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    replacement = resp.json()
    assert replacement["rescheduled_from_id"] == appointment["id"]
    assert replacement["scheduled_date"] == new_date
    assert replacement["reschedule_reason"] == "Doctor unavailable"

    old = client.get(f"/api/v1/followups/{appointment['id']}", headers=headers).json()
    assert old["status"] == "rescheduled"

    # only scheduled/missed appointments can be rescheduled
    again = client.post(
        f"/api/v1/followups/{appointment['id']}/reschedule",
        json={"scheduled_date": new_date},
        headers=headers,
    )
    assert again.status_code == 409


def test_reschedule_rejects_past_date(client: TestClient):
    account = register(client)
    appointment = _create_followup(client, account)
    resp = client.post(
        f"/api/v1/followups/{appointment['id']}/reschedule",
        json={"scheduled_date": (date.today() - timedelta(days=1)).isoformat()},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 422


def test_professional_hospital_scoping(client: TestClient, db):
    hospital = create_hospital(db, "Square Hospital")
    other_hospital = create_hospital(db, "Evercare Hospital")
    professional = make_professional(client, db, hospital_id=hospital)
    other_professional = make_professional(client, db, hospital_id=other_hospital)

    patient = create_patient(client, db, hospital_id=hospital)
    appointment = _create_followup(client, patient, discharge_record_id=patient["record_id"])

    assert (
        client.get(f"/api/v1/followups/{appointment['id']}", headers=auth(professional["token"])).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/followups/{appointment['id']}", headers=auth(other_professional["token"])
        ).status_code
        == 404
    )


def test_caregiver_needs_scope(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    appointment = _create_followup(client, patient)

    assert (
        client.get(f"/api/v1/followups/{appointment['id']}", headers=auth(caregiver["token"])).status_code
        == 404
    )
    grant_consent(client, patient, caregiver, scopes=["followups"])
    assert (
        client.get(f"/api/v1/followups/{appointment['id']}", headers=auth(caregiver["token"])).status_code
        == 200
    )


# ---------------------------------------------------------------------------
# Care tasks
# ---------------------------------------------------------------------------


def test_task_crud_and_status(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    created = client.post(
        "/api/v1/tasks",
        json={"title": "Change wound dressing", "task_type": "wound_care", "due_date": date.today().isoformat()},
        headers=headers,
    )
    assert created.status_code == 201
    task = created.json()
    assert task["status"] == "pending"

    done = client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "done"}, headers=headers)
    assert done.status_code == 200
    assert done.json()["completed_at"] is not None
    assert done.json()["completed_by"] == account["user"]["id"]

    reopened = client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "pending"}, headers=headers)
    assert reopened.json()["completed_at"] is None

    listed = client.get("/api/v1/tasks", headers=headers)
    assert listed.json()["total"] == 1


def test_task_type_validation(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/tasks", json={"title": "X", "task_type": "surgery"}, headers=auth(account["token"])
    )
    assert resp.status_code == 422


def test_task_isolation(client: TestClient):
    patient = register(client)
    other = register(client)
    task = client.post("/api/v1/tasks", json={"title": "Rest"}, headers=auth(patient["token"])).json()
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=auth(other["token"])).status_code == 404


def test_pagination_bounds(client: TestClient):
    account = register(client)
    resp = client.get("/api/v1/tasks?page_size=500", headers=auth(account["token"]))
    assert resp.status_code == 422
