"""Analytics tests (Module K)."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.helpers import (
    auth,
    create_hospital,
    create_patient,
    grant_consent,
    make_admin,
    make_professional,
    register,
)


def test_patient_analytics_math(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    today = date.today()

    order = client.post(
        "/api/v1/medications",
        json={
            "name": "Amlodipine",
            "dosage_text": "5 mg",
            "start_date": (today - timedelta(days=1)).isoformat(),
            "schedule_times": ["00:00"],
        },
        headers=headers,
    ).json()
    client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": f"{(today - timedelta(days=1)).isoformat()}T00:00:00+00:00", "status": "taken"},
        headers=headers,
    )
    client.post(
        "/api/v1/followups",
        json={"scheduled_date": today.isoformat(), "purpose": "Check"},
        headers=headers,
    )
    followup = client.get("/api/v1/followups", headers=headers).json()["items"][0]
    client.post(f"/api/v1/followups/{followup['id']}/status", json={"status": "completed"}, headers=headers)
    task = client.post("/api/v1/tasks", json={"title": "Walk 10 minutes"}, headers=headers).json()
    client.post(f"/api/v1/tasks/{task['id']}/status", json={"status": "done"}, headers=headers)

    body = client.get("/api/v1/analytics/patient?range=7d", headers=headers).json()
    assert body["adherence"]["expected"] == 2  # yesterday + today (00:00 slot)
    assert body["adherence"]["taken"] == 1
    assert body["adherence"]["rate"] == 0.5
    assert body["followups"] == {"scheduled": 0, "completed": 1, "missed": 0}
    assert body["tasks"] == {"pending": 0, "done": 1}
    types = {item["type"] for item in body["activity"]}
    assert {"medication", "followup", "task"} <= types


def test_patient_analytics_range_validation(client: TestClient):
    account = register(client)
    assert client.get("/api/v1/analytics/patient?range=1y", headers=auth(account["token"])).status_code == 422


def test_patient_analytics_access(client: TestClient):
    patient = register(client)
    other = register(client)
    caregiver = register(client, role="caregiver")
    assert (
        client.get(
            f"/api/v1/analytics/patient?patient_id={patient['user']['id']}", headers=auth(other["token"])
        ).status_code
        == 404
    )
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert (
        client.get(
            f"/api/v1/analytics/patient?patient_id={patient['user']['id']}", headers=auth(caregiver["token"])
        ).status_code
        == 200
    )


def test_hospital_analytics_is_scoped_and_deidentified(client: TestClient, db):
    hospital = create_hospital(db, "Dhaka Medical")
    other_hospital = create_hospital(db, "Other Hospital")
    professional = make_professional(client, db, hospital_id=hospital)
    other_professional = make_professional(client, db, hospital_id=other_hospital)

    patient = create_patient(client, db, hospital_id=hospital)
    other_patient = create_patient(client, db, hospital_id=other_hospital)
    assert patient["record_id"] and other_patient["record_id"]

    body = client.get("/api/v1/analytics/hospital?range=7d", headers=auth(professional["token"]))
    assert body.status_code == 200, body.text
    data = body.json()
    # only this hospital's record is counted
    assert sum(day["count"] for day in data["discharges"]) == 1
    # no patient identifier anywhere
    text = str(data)
    assert patient["user"]["id"] not in text
    assert other_patient["user"]["id"] not in text
    assert set(data) == {"discharges", "followup_completion", "documentation_gaps", "support_activity"}

    other_view = client.get("/api/v1/analytics/hospital?range=7d", headers=auth(other_professional["token"])).json()
    assert sum(day["count"] for day in other_view["discharges"]) == 1


def test_hospital_analytics_permissions(client: TestClient, db):
    patient = register(client)
    assert client.get("/api/v1/analytics/hospital", headers=auth(patient["token"])).status_code == 403

    unverified = make_professional(client, db, verified=False)
    assert client.get("/api/v1/analytics/hospital", headers=auth(unverified["token"])).status_code == 403

    no_hospital = make_professional(client, db)
    assert client.get("/api/v1/analytics/hospital", headers=auth(no_hospital["token"])).status_code == 403

    admin = make_admin(client, db)
    assert client.get("/api/v1/analytics/hospital", headers=auth(admin["token"])).status_code == 200


def test_overview_admin_only(client: TestClient, db):
    account = register(client)
    assert client.get("/api/v1/analytics/overview", headers=auth(account["token"])).status_code == 403

    admin = make_admin(client, db)
    body = client.get("/api/v1/analytics/overview", headers=auth(admin["token"]))
    assert body.status_code == 200
    data = body.json()
    assert data["users"]["total"] >= 2
    assert "patient" in data["users"]["by_role"]
    assert set(data["notifications"]) == {"pending", "sent", "not_sent", "read", "unread"}


def test_hospital_admin_is_isolated_to_their_facility(client: TestClient, db):
    import uuid

    from app.models import User

    hospital_a = create_hospital(db, "Hospital A")
    hospital_b = create_hospital(db, "Hospital B")
    create_patient(client, db, hospital_id=hospital_a)
    create_patient(client, db, hospital_id=hospital_b)

    # promote a registered account to hospital administrator
    account = register(client)
    user = db.get(User, uuid.UUID(account["user"]["id"]))
    user.role = "hospital_admin"
    db.commit()

    # unlinked administrators get no cross-facility aggregates at all
    denied = client.get("/api/v1/analytics/hospital?range=7d", headers=auth(account["token"]))
    assert denied.status_code == 403

    # a platform administrator links the account to hospital A
    platform = make_admin(client, db)
    linked = client.patch(
        f"/api/v1/admin/users/{account['user']['id']}",
        json={"hospital_id": str(hospital_a)},
        headers=auth(platform["token"]),
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["hospital_id"] == str(hospital_a)

    body = client.get("/api/v1/analytics/hospital?range=7d", headers=auth(account["token"]))
    assert body.status_code == 200
    # only hospital A's single record is visible - never hospital B's
    assert sum(day["count"] for day in body.json()["discharges"]) == 1

    # an unknown hospital cannot be assigned
    assert (
        client.patch(
            f"/api/v1/admin/users/{account['user']['id']}",
            json={"hospital_id": str(uuid.uuid4())},
            headers=auth(platform["token"]),
        ).status_code
        == 404
    )
