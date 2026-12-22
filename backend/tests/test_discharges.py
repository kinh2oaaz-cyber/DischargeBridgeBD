"""Discharge record CRUD, isolation and summary tests (Module C)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import (
    auth,
    create_hospital,
    create_patient,
    grant_consent,
    make_professional,
    register,
)


def _create(client: TestClient, account: dict, **overrides) -> dict:
    payload = {"title": "Appendectomy", "hospital_name": "Dhaka Medical College Hospital", **overrides}
    resp = client.post("/api/v1/discharges", json=payload, headers=auth(account["token"]))
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_list_get_update_delete(client: TestClient):
    account = register(client)
    headers = auth(account["token"])

    record = _create(client, account, source_text="Discharge after appendectomy.")
    assert record["status"] == "draft"
    assert record["patient_user_id"] == account["user"]["id"]

    listed = client.get("/api/v1/discharges", headers=headers).json()
    assert listed["total"] == 1
    assert listed["items"][0]["title"] == "Appendectomy"

    detail = client.get(f"/api/v1/discharges/{record['id']}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert set(body) == {
        "record",
        "documents",
        "extraction",
        "medication_orders",
        "follow_ups",
        "care_tasks",
        "warning_events",
    }
    assert body["extraction"] is None

    updated = client.patch(
        f"/api/v1/discharges/{record['id']}", json={"title": "Appendectomy (reviewed)"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Appendectomy (reviewed)"

    assert client.delete(f"/api/v1/discharges/{record['id']}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/discharges/{record['id']}", headers=headers).status_code == 404
    assert client.get("/api/v1/discharges", headers=headers).json()["total"] == 0


def test_record_isolation(client: TestClient):
    owner = register(client)
    other = register(client)
    record = _create(client, owner)
    other_headers = auth(other["token"])

    assert client.get(f"/api/v1/discharges/{record['id']}", headers=other_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/discharges/{record['id']}", json={"title": "Hijacked"}, headers=other_headers
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/discharges/{record['id']}", headers=other_headers).status_code == 404
    assert client.get("/api/v1/discharges", headers=other_headers).json()["total"] == 0


def test_status_filter_validation(client: TestClient):
    account = register(client)
    assert (
        client.get("/api/v1/discharges?status=unknown", headers=auth(account["token"])).status_code == 422
    )


def test_caregiver_access_requires_consent(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    record = _create(client, patient)

    assert (
        client.get(f"/api/v1/discharges/{record['id']}", headers=auth(caregiver["token"])).status_code
        == 404
    )
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert (
        client.get(f"/api/v1/discharges/{record['id']}", headers=auth(caregiver["token"])).status_code
        == 200
    )


def test_caregiver_can_create_for_consented_patient(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    grant_consent(client, patient, caregiver, scopes=["discharges"])

    created = client.post(
        "/api/v1/discharges",
        json={"title": "Follow-up record", "patient_id": patient["user"]["id"]},
        headers=auth(caregiver["token"]),
    )
    assert created.status_code == 201, created.text
    assert created.json()["patient_user_id"] == patient["user"]["id"]

    # without the patient id a caregiver cannot create a record
    assert (
        client.post("/api/v1/discharges", json={"title": "X"}, headers=auth(caregiver["token"])).status_code
        == 400
    )


def test_professional_hospital_scoping(client: TestClient, db):
    hospital = create_hospital(db, "Square Hospital")
    other_hospital = create_hospital(db, "Evercare Hospital")
    professional = make_professional(client, db, hospital_id=hospital)
    other_professional = make_professional(client, db, hospital_id=other_hospital)
    patient = create_patient(client, db, hospital_id=hospital)

    record_id = patient["record_id"]
    assert (
        client.get(f"/api/v1/discharges/{record_id}", headers=auth(professional["token"])).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/discharges/{record_id}", headers=auth(other_professional["token"])).status_code
        == 404
    )
    # the list for the other hospital is empty
    assert (
        client.get("/api/v1/discharges", headers=auth(other_professional["token"])).json()["total"] == 0
    )


def test_summary_includes_disclaimer(client: TestClient):
    account = register(client)
    record = _create(client, account)
    summary = client.get(f"/api/v1/discharges/{record['id']}/summary", headers=auth(account["token"]))
    assert summary.status_code == 200
    body = summary.json()
    assert body["disclaimer"] == (
        "AI-generated explanations are educational support, not official medical instructions."
    )
    assert body["patient"]["name"] == account["user"]["full_name"]
    assert body["generated_at"]
