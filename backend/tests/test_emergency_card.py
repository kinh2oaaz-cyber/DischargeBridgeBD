"""Emergency QR health card tests (Stage 2, Feature D)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import auth, register

ALL_FIELDS = ["name", "blood_group", "emergency_contact", "medications", "discharge", "instructions"]


def _save_card(client: TestClient, account: dict, **overrides) -> dict:
    payload = {"fields": ALL_FIELDS, "instructions": "Call my wife first.", **overrides}
    resp = client.put("/api/v1/emergency-cards/me", json=payload, headers=auth(account["token"]))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _prepared_patient(client: TestClient) -> dict:
    account = register(client)
    headers = auth(account["token"])
    client.put(
        "/api/v1/users/me/profile",
        json={
            "blood_group": "B+",
            "emergency_contact_name": "Fatima",
            "emergency_contact_phone": "+8801700000000",
        },
        headers=headers,
    )
    client.post(
        "/api/v1/medications",
        json={"name": "Napa", "dosage_text": "500 mg", "schedule_times": ["08:00"]},
        headers=headers,
    )
    return account


def test_create_preview_and_public_view(client: TestClient):
    account = _prepared_patient(client)
    headers = auth(account["token"])

    card = _save_card(client, account)
    token = card["link_token"]
    assert token
    assert card["is_active"] is True

    # the token is only ever returned on creation/regeneration
    meta = client.get("/api/v1/emergency-cards/me", headers=headers).json()
    assert meta["link_token"] is None
    assert meta["access_count"] == 0

    preview = client.get("/api/v1/emergency-cards/me/preview", headers=headers).json()
    assert preview["blood_group"] == "B+"
    assert preview["emergency_contact"]["name"] == "Fatima"
    assert preview["medications"][0]["name"] == "Napa"
    assert preview["medications"][0]["times"] == ["08:00"]
    assert preview["sources"]["medications"] == "hospital_document"
    assert preview["sources"]["instructions"] == "patient_reported"
    assert "disclaimer" in preview

    # public, unauthenticated access with the token
    public = client.get(f"/api/v1/emergency/{token}")
    assert public.status_code == 200
    body = public.json()
    assert body["name"] == account["user"]["full_name"]
    assert body["instructions"] == "Call my wife first."
    # nothing sensitive leaks
    assert "email" not in body
    assert account["email"] not in str(body)

    # access is counted and logged
    assert client.get("/api/v1/emergency-cards/me", headers=headers).json()["access_count"] == 1
    log = client.get("/api/v1/emergency-cards/me/access-log", headers=headers).json()
    assert log["items"][0]["action"] == "view"


def test_field_selection_limits_exposure(client: TestClient):
    account = _prepared_patient(client)
    _save_card(client, account, fields=["name"], instructions="secret instruction")
    preview = client.get("/api/v1/emergency-cards/me/preview", headers=auth(account["token"])).json()
    assert preview["name"]
    assert preview["medications"] == []
    assert preview["blood_group"] is None
    assert preview["instructions"] is None


def test_invalid_token_is_404(client: TestClient):
    assert client.get("/api/v1/emergency/not-a-real-token").status_code == 404


def test_revoke_and_regenerate(client: TestClient):
    account = _prepared_patient(client)
    headers = auth(account["token"])
    old_token = _save_card(client, account)["link_token"]
    assert client.get(f"/api/v1/emergency/{old_token}").status_code == 200

    revoked = client.post("/api/v1/emergency-cards/me/revoke", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["is_active"] is False
    assert client.get(f"/api/v1/emergency/{old_token}").status_code == 404

    regenerated = client.post("/api/v1/emergency-cards/me/regenerate", headers=headers).json()
    new_token = regenerated["link_token"]
    assert new_token and new_token != old_token
    assert client.get(f"/api/v1/emergency/{old_token}").status_code == 404
    assert client.get(f"/api/v1/emergency/{new_token}").status_code == 200


def test_only_patients_create_and_only_owner_reads(client: TestClient):
    caregiver = register(client, role="caregiver")
    assert (
        client.put(
            "/api/v1/emergency-cards/me",
            json={"fields": ["name"]},
            headers=auth(caregiver["token"]),
        ).status_code
        == 403
    )

    owner = _prepared_patient(client)
    _save_card(client, owner)
    other = register(client)
    assert client.get("/api/v1/emergency-cards/me", headers=auth(other["token"])).status_code == 404
    assert client.get("/api/v1/emergency-cards/me/access-log", headers=auth(other["token"])).status_code == 404


def test_saving_a_revoked_card_issues_a_new_token(client: TestClient):
    account = _prepared_patient(client)
    headers = auth(account["token"])
    old_token = _save_card(client, account)["link_token"]
    client.post("/api/v1/emergency-cards/me/revoke", headers=headers)

    saved = _save_card(client, account)
    assert saved["is_active"] is True
    assert saved["link_token"] and saved["link_token"] != old_token
    assert client.get(f"/api/v1/emergency/{old_token}").status_code == 404
    assert client.get(f"/api/v1/emergency/{saved['link_token']}").status_code == 200


def test_fields_are_validated(client: TestClient):
    account = register(client)
    resp = client.put(
        "/api/v1/emergency-cards/me",
        json={"fields": ["name", "passport_number"]},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 422
