"""Profile & preference tests (Module A)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import auth, register


def test_profile_requires_authentication(client: TestClient):
    assert client.get("/api/v1/users/me/profile").status_code == 401


def test_patient_profile_includes_demographics(client: TestClient):
    account = register(client, role="patient")
    resp = client.get("/api/v1/users/me/profile", headers=auth(account["token"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["user"]["email"] == account["email"]
    assert body["patient_profile"]["primary_language"] == "en"
    assert body["professional_profile"] is None


def test_patient_updates_profile(client: TestClient):
    account = register(client, role="patient")
    resp = client.put(
        "/api/v1/users/me/profile",
        json={
            "date_of_birth": "1994-03-12",
            "sex": "female",
            "blood_group": "B+",
            "district": "Chattogram",
            "emergency_contact_name": "Rahim",
            "emergency_contact_phone": "+8801700000000",
            "primary_language": "bn",
        },
        headers=auth(account["token"]),
    )
    assert resp.status_code == 200, resp.text
    profile = resp.json()["patient_profile"]
    assert profile["date_of_birth"] == "1994-03-12"
    assert profile["blood_group"] == "B+"
    assert profile["district"] == "Chattogram"
    assert profile["primary_language"] == "bn"


def test_profile_rejects_invalid_values(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    assert client.put("/api/v1/users/me/profile", json={"blood_group": "Z+"}, headers=headers).status_code == 422
    assert client.put("/api/v1/users/me/profile", json={"sex": "unknown"}, headers=headers).status_code == 422
    future = "2999-01-01"
    assert client.put("/api/v1/users/me/profile", json={"date_of_birth": future}, headers=headers).status_code == 422


def test_professional_profile_update_and_field_rejection(client: TestClient, db):
    from tests.helpers import make_professional

    account = make_professional(client, db)
    headers = auth(account["token"])

    ok = client.put("/api/v1/users/me/profile", json={"designation": "Registrar"}, headers=headers)
    assert ok.status_code == 200, ok.text
    assert ok.json()["professional_profile"]["designation"] == "Registrar"

    rejected = client.put(
        "/api/v1/users/me/profile", json={"date_of_birth": "1990-01-01"}, headers=headers
    )
    assert rejected.status_code == 400
    assert rejected.json()["code"] == "invalid_profile_fields"


def test_caregiver_has_no_editable_profile(client: TestClient):
    account = register(client, role="caregiver")
    resp = client.put(
        "/api/v1/users/me/profile", json={"district": "Dhaka"}, headers=auth(account["token"])
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "no_editable_profile"


def test_preferences_round_trip_and_merge(client: TestClient):
    account = register(client)
    headers = auth(account["token"])

    initial = client.get("/api/v1/users/me/preferences", headers=headers)
    assert initial.status_code == 200
    assert initial.json() == {"notification_prefs": {}, "ui_prefs": {}}

    first = client.put(
        "/api/v1/users/me/preferences",
        json={"notification_prefs": {"channel": "in_app"}, "ui_prefs": {"theme": "light"}},
        headers=headers,
    )
    assert first.status_code == 200
    assert first.json()["notification_prefs"] == {"channel": "in_app"}

    second = client.put(
        "/api/v1/users/me/preferences",
        json={"notification_prefs": {"medication_reminders": False}},
        headers=headers,
    )
    # shallow merge keeps the existing keys
    assert second.json()["notification_prefs"] == {
        "channel": "in_app",
        "medication_reminders": False,
    }
    assert second.json()["ui_prefs"] == {"theme": "light"}
