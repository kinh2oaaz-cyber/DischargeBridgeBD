"""Shared family care task tests (Stage 1, Feature 5)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Notification
from tests.helpers import auth, grant_consent, register


def _task(client: TestClient, patient: dict, title: str = "Buy medicines") -> dict:
    resp = client.post("/api/v1/tasks", json={"title": title}, headers=auth(patient["token"]))
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_assign_accept_complete_flow(client: TestClient, db):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    grant_consent(client, patient, caregiver, scopes=["tasks"])
    task = _task(client, patient)

    assigned = client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": caregiver["user"]["id"], "priority": "high", "note": "Please pick up from the pharmacy"},
        headers=auth(patient["token"]),
    )
    assert assigned.status_code == 200, assigned.text
    body = assigned.json()
    assert body["status"] == "assigned"
    assert body["assigned_to_user_id"] == caregiver["user"]["id"]
    assert body["priority"] == "high"

    # the caregiver is notified (in-app delivery is honest)
    notification = db.execute(select(Notification)).scalars().first()
    assert notification is not None
    assert notification.type == "care_task"
    assert notification.delivery_status == "sent"

    # the caregiver sees it in their own list
    mine = client.get("/api/v1/tasks/assigned", headers=auth(caregiver["token"])).json()
    assert mine["total"] == 1

    accepted = client.post(f"/api/v1/tasks/{task['id']}/accept", headers=auth(caregiver["token"]))
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "in_progress"
    assert accepted.json()["accepted_at"] is not None

    completed = client.post(
        f"/api/v1/tasks/{task['id']}/complete",
        json={"note": "Bought and delivered"},
        headers=auth(caregiver["token"]),
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"
    assert completed.json()["completion_note"] == "Bought and delivered"

    # the patient gets a completion notification
    patient_notification = db.execute(
        select(Notification).where(Notification.user_id == __import__("uuid").UUID(patient["user"]["id"]))
    ).scalars().first()
    assert patient_notification is not None

    events = client.get(f"/api/v1/tasks/{task['id']}/events", headers=auth(patient["token"])).json()
    assert [event["action"] for event in events] == ["assigned", "accepted", "completed"]


def test_assignment_requires_consent(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    task = _task(client, patient)

    resp = client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": caregiver["user"]["id"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "no_consent"


def test_assignment_validation(client: TestClient, db):
    patient = register(client)
    stranger = register(client)
    other_patient = register(client)
    task = _task(client, patient)

    # someone else cannot assign
    assert (
        client.post(
            f"/api/v1/tasks/{task['id']}/assign",
            json={"caregiver_user_id": other_patient["user"]["id"]},
            headers=auth(stranger["token"]),
        ).status_code
        == 404
    )
    # the target must be a caregiver account
    grant_consent(client, patient, register(client, role="caregiver"), scopes=["tasks"])
    resp = client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": other_patient["user"]["id"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 404


def test_only_assignee_can_accept(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    other = register(client, role="caregiver")
    grant_consent(client, patient, caregiver, scopes=["tasks"])
    task = _task(client, patient)
    client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": caregiver["user"]["id"]},
        headers=auth(patient["token"]),
    )
    assert client.post(f"/api/v1/tasks/{task['id']}/accept", headers=auth(other["token"])).status_code == 404


def test_reassign_and_history(client: TestClient):
    patient = register(client)
    first = register(client, role="caregiver")
    second = register(client, role="caregiver")
    grant_consent(client, patient, first, scopes=["tasks"])
    grant_consent(client, patient, second, scopes=["tasks"])
    task = _task(client, patient)

    client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": first["user"]["id"]},
        headers=auth(patient["token"]),
    )
    reassigned = client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": second["user"]["id"], "note": "You are closer"},
        headers=auth(patient["token"]),
    )
    assert reassigned.json()["assigned_to_user_id"] == second["user"]["id"]

    events = client.get(f"/api/v1/tasks/{task['id']}/events", headers=auth(patient["token"])).json()
    assert [event["action"] for event in events] == ["assigned", "assigned"]


def test_consent_revocation_blocks_caregiver(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    consent_id = grant_consent(client, patient, caregiver, scopes=["tasks"])
    task = _task(client, patient)
    client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"caregiver_user_id": caregiver["user"]["id"]},
        headers=auth(patient["token"]),
    )

    client.post(f"/api/v1/consents/{consent_id}/revoke", headers=auth(patient["token"]))
    assert client.post(f"/api/v1/tasks/{task['id']}/accept", headers=auth(caregiver["token"])).status_code == 404
    # the assigned list is empty too (consent is re-checked on every read)
    assert client.get("/api/v1/tasks/assigned", headers=auth(caregiver["token"])).json()["total"] == 0
    # the underlying task still exists for the patient
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=auth(patient["token"])).status_code == 200


def test_invalid_transitions(client: TestClient):
    patient = register(client)
    task = _task(client, patient)
    headers = auth(patient["token"])

    assert (
        client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "in_progress"}, headers=headers).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "done"}, headers=headers).status_code == 200
    )
    # a done task cannot jump to assigned/cancelled directly
    assert (
        client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "cancelled"}, headers=headers).status_code
        == 409
    )
    # ... but it can be reopened
    assert (
        client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "pending"}, headers=headers).status_code
        == 200
    )
