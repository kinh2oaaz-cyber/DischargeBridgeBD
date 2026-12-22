"""Caregiver consent tests (Module H)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.helpers import auth, register


def _invite(client: TestClient, patient: dict, caregiver: dict, scopes=None) -> dict:
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": caregiver["email"], "scopes": scopes or ["discharges", "medications"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_patient_invites_caregiver(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")

    consent = _invite(client, patient, caregiver)
    assert consent["status"] == "pending"
    assert consent["scopes"] == ["discharges", "medications"]
    assert consent["patient"]["id"] == patient["user"]["id"]
    assert consent["caregiver"]["id"] == caregiver["user"]["id"]


def test_only_patients_can_invite(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": patient["email"], "scopes": ["discharges"]},
        headers=auth(caregiver["token"]),
    )
    assert resp.status_code == 403


def test_invite_unknown_email_is_404(client: TestClient):
    patient = register(client, role="patient")
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": "ghost@example.com", "scopes": ["discharges"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 404


def test_invite_self_rejected(client: TestClient):
    patient = register(client, role="patient")
    # a patient is not a caregiver anyway, but self-invite is checked first
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": patient["email"], "scopes": ["discharges"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 400


def test_invite_non_caregiver_account_rejected(client: TestClient):
    patient = register(client, role="patient")
    other_patient = register(client, role="patient")
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": other_patient["email"], "scopes": ["discharges"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "not_a_caregiver"


def test_invite_requires_valid_scopes(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    headers = auth(patient["token"])
    assert (
        client.post(
            "/api/v1/consents",
            json={"caregiver_email": caregiver["email"], "scopes": []},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/consents",
            json={"caregiver_email": caregiver["email"], "scopes": ["everything"]},
            headers=headers,
        ).status_code
        == 422
    )


def test_duplicate_invite_conflicts(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    _invite(client, patient, caregiver)
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": caregiver["email"], "scopes": ["tasks"]},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 409


def test_list_outgoing_and_incoming(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    _invite(client, patient, caregiver)

    outgoing = client.get("/api/v1/consents?direction=outgoing", headers=auth(patient["token"]))
    assert outgoing.status_code == 200
    assert len(outgoing.json()) == 1

    incoming = client.get("/api/v1/consents?direction=incoming", headers=auth(caregiver["token"]))
    assert len(incoming.json()) == 1
    # and the patient has nothing incoming
    assert client.get("/api/v1/consents?direction=incoming", headers=auth(patient["token"])).json() == []
    # invalid direction
    assert client.get("/api/v1/consents?direction=sideways", headers=auth(patient["token"])).status_code == 422


def test_accept_flow_and_state_machine(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    stranger = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)

    # only the invited caregiver can accept; others see 404 (existence hidden)
    assert (
        client.post(f"/api/v1/consents/{consent['id']}/accept", headers=auth(stranger["token"])).status_code
        == 404
    )

    accepted = client.post(
        f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"])
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "active"
    assert accepted.json()["granted_at"] is not None

    # accepting twice is a conflict
    again = client.post(
        f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"])
    )
    assert again.status_code == 409


def test_decline(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)
    resp = client.post(f"/api/v1/consents/{consent['id']}/decline", headers=auth(caregiver["token"]))
    assert resp.status_code == 200
    assert resp.json()["status"] == "revoked"


def test_revoke_by_patient_only(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)
    client.post(f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"]))

    # the caregiver cannot revoke someone else's consent
    assert (
        client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=auth(caregiver["token"])).status_code
        == 404
    )
    revoked = client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=auth(patient["token"]))
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    # second revoke conflicts
    assert (
        client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=auth(patient["token"])).status_code
        == 409
    )


def test_revoked_consent_can_be_renewed(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)
    client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=auth(patient["token"]))

    renewed = client.post(
        "/api/v1/consents",
        json={"caregiver_email": caregiver["email"], "scopes": ["tasks"]},
        headers=auth(patient["token"]),
    )
    assert renewed.status_code == 201, renewed.text
    assert renewed.json()["id"] == consent["id"]
    assert renewed.json()["status"] == "pending"
    assert renewed.json()["scopes"] == ["tasks"]


def test_access_log_visibility(client: TestClient, db):
    from app.models import User
    from app.services.audit import record_patient_access

    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    stranger = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)
    client.post(f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"]))

    patient_row = db.get(User, uuid.UUID(patient["user"]["id"]))
    caregiver_row = db.get(User, uuid.UUID(caregiver["user"]["id"]))
    record_patient_access(
        db, user=caregiver_row, patient_user_id=patient_row.id, resource="discharges"
    )
    db.commit()

    # the patient sees who accessed their data
    own = client.get(f"/api/v1/consents/{patient['user']['id']}/access-log", headers=auth(patient["token"]))
    assert own.status_code == 200, own.text
    body = own.json()
    assert body["total"] == 1
    entry = body["items"][0]
    assert entry["actor"]["id"] == caregiver["user"]["id"]
    assert entry["resource"] == "discharges"

    # the consented caregiver can also see it
    as_caregiver = client.get(
        f"/api/v1/consents/{patient['user']['id']}/access-log", headers=auth(caregiver["token"])
    )
    assert as_caregiver.status_code == 200

    # an unrelated caregiver cannot
    assert (
        client.get(
            f"/api/v1/consents/{patient['user']['id']}/access-log", headers=auth(stranger["token"])
        ).status_code
        == 404
    )


def test_access_log_hidden_after_revocation(client: TestClient):
    patient = register(client, role="patient")
    caregiver = register(client, role="caregiver")
    consent = _invite(client, patient, caregiver)
    client.post(f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"]))
    client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=auth(patient["token"]))

    resp = client.get(
        f"/api/v1/consents/{patient['user']['id']}/access-log", headers=auth(caregiver["token"])
    )
    assert resp.status_code == 404
