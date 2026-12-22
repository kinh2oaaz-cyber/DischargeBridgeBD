"""Recovery check-in, symptom and wound observation tests (Stage 1, Feature 1)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from sqlalchemy import select

from seed_content import seed_warning_rules
from tests.helpers import (
    auth,
    create_hospital,
    create_patient,
    grant_consent,
    make_professional,
    register,
)


def _checkin(client: TestClient, account: dict, **overrides):
    payload = {"overall_feeling": 4, **overrides}
    return client.post("/api/v1/recovery/checkins", json=payload, headers=auth(account["token"]))


def _png() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def test_catalogue_is_bilingual(client: TestClient):
    account = register(client)
    body = client.get("/api/v1/recovery/catalogue", headers=auth(account["token"])).json()
    keys = {item["key"] for item in body["symptoms"]}
    assert {"fever", "breathlessness", "wound_redness"} <= keys
    assert all(item["bn"] for item in body["symptoms"])
    assert [step["key"] for step in body["pain_scale"]] == ["none", "mild", "moderate", "severe"]


def test_create_checkin_with_symptoms(client: TestClient):
    account = register(client)
    resp = _checkin(
        client,
        account,
        pain_score=6,
        pain_location="abdomen",
        pain_trend="worsening",
        temperature_c=38.2,
        systolic=120,
        diastolic=80,
        oxygen_saturation=97,
        notes="Feeling weak",
        symptoms=[{"symptom_key": "fever", "severity": 6, "trend": "worsening"}],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["checkin"]["pain_score"] == 6
    assert body["pain_label"]["key"] == "moderate"
    assert body["symptoms"][0]["label_en"] == "Fever"
    assert body["symptoms"][0]["label_bn"] == "জ্বর"
    assert body["warning"]["disclaimer"]


def test_pain_labels():
    from app.services.recovery import pain_label

    assert pain_label(0)["key"] == "none"
    assert pain_label(3)["key"] == "mild"
    assert pain_label(4)["key"] == "moderate"
    assert pain_label(10)["key"] == "severe"
    assert pain_label(None) is None


def test_measurement_validation(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    cases = [
        {"overall_feeling": 3, "systolic": 120},  # diastolic missing
        {"overall_feeling": 3, "systolic": 80, "diastolic": 90},  # inverted
        {"overall_feeling": 3, "oxygen_saturation": 120},
        {"overall_feeling": 3, "temperature_c": 50},
        {"overall_feeling": 3, "blood_glucose": 900},
        {"overall_feeling": 0},
        {"overall_feeling": 3, "pain_score": 11},
    ]
    for payload in cases:
        assert client.post("/api/v1/recovery/checkins", json=payload, headers=headers).status_code == 422, payload


def test_symptom_needs_identity(client: TestClient):
    account = register(client)
    resp = _checkin(client, account, symptoms=[{"severity": 5}])
    assert resp.status_code == 422


def test_custom_symptom(client: TestClient):
    account = register(client)
    body = _checkin(client, account, symptoms=[{"custom_text": "Pins and needles in my foot", "severity": 3}]).json()
    assert body["symptoms"][0]["custom_text"].startswith("Pins and needles")
    assert body["symptoms"][0]["label_en"] is None


def test_checkin_isolation(client: TestClient):
    owner = register(client)
    other = register(client)
    created = _checkin(client, owner).json()

    assert (
        client.get(f"/api/v1/recovery/checkins/{created['checkin']['id']}", headers=auth(other["token"])).status_code
        == 404
    )
    assert client.get("/api/v1/recovery/checkins", headers=auth(other["token"])).json()["total"] == 0


def test_caregiver_consent_required(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    created = _checkin(client, patient).json()
    url = f"/api/v1/recovery/checkins/{created['checkin']['id']}"

    assert client.get(url, headers=auth(caregiver["token"])).status_code == 404
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 200


def test_professional_hospital_scope(client: TestClient, db):
    hospital = create_hospital(db, "Square")
    other_hospital = create_hospital(db, "Evercare")
    professional = make_professional(client, db, hospital_id=hospital)
    other_professional = make_professional(client, db, hospital_id=other_hospital)
    patient = create_patient(client, db, hospital_id=hospital)

    created = _checkin(client, patient, discharge_record_id=patient["record_id"]).json()
    url = f"/api/v1/recovery/checkins/{created['checkin']['id']}"
    assert client.get(url, headers=auth(professional["token"])).status_code == 200
    assert client.get(url, headers=auth(other_professional["token"])).status_code == 404
    # professionals may read but never edit patient-reported data
    assert (
        client.patch(url, json={"notes": "changed"}, headers=auth(professional["token"])).status_code == 403
    )


def test_edit_preserves_history(client: TestClient):
    account = register(client)
    created = _checkin(client, account, notes="First note").json()
    checkin_id = created["checkin"]["id"]
    headers = auth(account["token"])

    updated = client.patch(
        f"/api/v1/recovery/checkins/{checkin_id}", json={"notes": "Corrected note", "pain_score": 2}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["checkin"]["notes"] == "Corrected note"

    history = client.get(f"/api/v1/recovery/checkins/{checkin_id}/history", headers=headers).json()
    assert history["items"]
    entry = history["items"][0]
    assert entry["action"] == "recovery.checkin_update"
    assert entry["before"]["notes"] == "First note"
    assert entry["after"]["notes"] == "Corrected note"


def test_warning_engine_integration(client: TestClient, db):
    from app.models import Notification, WarningEvent

    seed_warning_rules(db)
    patient = register(client)
    caregiver = register(client, role="caregiver")
    grant_consent(client, patient, caregiver, scopes=["discharges"])

    body = _checkin(client, patient, notes="I have chest pain and cannot breathe").json()
    assert body["warning"]["emergency"] is True
    assert body["warning"]["matches"]
    assert body["warning"]["events_created"] >= 1

    events = db.execute(select(WarningEvent)).scalars().all()
    assert events and events[0].level == "emergency"

    notifications = db.execute(select(Notification)).scalars().all()
    assert notifications and notifications[0].type == "warning_alert"


def test_warning_deduplicates_within_the_hour(client: TestClient, db):
    seed_warning_rules(db)
    patient = register(client)
    _checkin(client, patient, notes="chest pain")
    second = _checkin(client, patient, notes="chest pain again").json()
    assert second["warning"]["events_created"] == 0


def test_wound_observation_with_photo(client: TestClient):
    account = register(client)
    headers = auth(account["token"])

    empty = client.post("/api/v1/recovery/wounds", data={}, headers=headers)
    assert empty.status_code == 400

    created = client.post(
        "/api/v1/recovery/wounds",
        data={"redness": "true", "notes": "Looks red around the stitches"},
        files={"photo": ("wound.png", _png(), "image/png")},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    wound = created.json()
    assert wound["has_photo"] is True
    assert wound["redness"] is True

    photo = client.get(f"/api/v1/recovery/wounds/{wound['id']}/photo", headers=headers)
    assert photo.status_code == 200
    assert photo.headers["content-type"].startswith("image/png")

    listed = client.get("/api/v1/recovery/wounds", headers=headers).json()
    assert listed["total"] == 1

    # another patient cannot see it
    other = register(client)
    assert client.get(f"/api/v1/recovery/wounds/{wound['id']}/photo", headers=auth(other["token"])).status_code == 404


def test_wound_photo_type_is_restricted(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/recovery/wounds",
        data={"notes": "x"},
        files={"photo": ("x.pdf", b"%PDF-1.4", "application/pdf")},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 422
