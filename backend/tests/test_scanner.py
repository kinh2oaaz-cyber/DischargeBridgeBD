"""Discharge scanner tests (Stage 6). Gemini is always mocked."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from app.services import gemini
from tests.helpers import auth, create_hospital, grant_consent, make_professional, register
from tests.test_documents import make_pdf

SAMPLE = {
    "document_type": "discharge_summary",
    "language": "en",
    "page_count": 1,
    "patient_name": "Rahim Uddin",
    "hospital_name": "Dhaka Medical College Hospital",
    "department": "Surgery",
    "clinician_name": "Dr. Karim",
    "admission_date": "2026-01-02",
    "discharge_date": "2026-01-06",
    "diagnosis": "Acute appendicitis, post appendectomy",
    "hospital_course": "Underwent appendectomy without complication.",
    "medications": [
        {
            "name": "Ceftriaxone",
            "strength": "1 gm",
            "dosage": "1 vial",
            "route": "IV",
            "frequency": "twice daily",
            "duration": "5 days",
            "source_page": 1,
            "source_text": "Tab. Ceftriaxone 1 gm IV twice daily for 5 days",
            "verification_status": "clear",
        },
        {
            "name": "Paracetamol",
            "dosage": None,
            "verification_status": "missing_information",
            "source_text": "Tab. Paracetamol",
        },
    ],
    "follow_ups": [
        {
            "date": "2026-01-13",
            "department": "Surgery",
            "clinician": "Dr. Karim",
            "instructions": "Wound check",
            "verification_status": "clear",
        },
        {
            "date": "after 7 days",
            "instructions": "Review",
            "verification_status": "needs_review",
        },
    ],
    "recovery_instructions": [
        {"category": "wound_care", "instruction": "Keep the wound clean and dry", "verification_status": "clear"}
    ],
    "warning_signs": [{"text": "Return if fever or wound discharge", "source_page": 1}],
    "uncertain_items": [
        {"field": "medications[1].dosage", "reason_for_uncertainty": "Dose not written", "source_page": 1}
    ],
}


def _mock_gemini(monkeypatch, payload: dict | str = SAMPLE, configured: bool = True) -> None:
    monkeypatch.setattr(gemini, "is_configured", lambda: configured)
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(gemini, "analyze_document", lambda pages, prompt: text)


def _scan(client: TestClient, account: dict, *, pages: int = 1, record_id: str | None = None):
    files = [
        ("files", (f"page{index}.pdf", make_pdf(f"Discharge page {index}"), "application/pdf"))
        for index in range(1, pages + 1)
    ]
    data = {"record_id": record_id} if record_id else {}
    return client.post(
        "/api/v1/scanner/scan", files=files, data=data, headers=auth(account["token"])
    )


def test_multi_page_scan(client: TestClient, monkeypatch):
    _mock_gemini(monkeypatch)
    account = register(client)

    resp = _scan(client, account, pages=3)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["provider"] == "Google Gemini"
    assert body["version"] == 1
    assert len(body["documents"]) == 3
    assert all(doc["extraction_status"] == "complete" for doc in body["documents"])
    assert body["result"]["medications"][0]["name"] == "Ceftriaxone"

    extraction = client.get(
        f"/api/v1/discharges/{body['record_id']}/extraction", headers=auth(account["token"])
    ).json()
    assert extraction["extraction_source"] == "ai"
    assert extraction["needs_review"] is True
    assert extraction["patient_name"] == "Rahim Uddin"
    assert extraction["diagnosis"].startswith("Acute appendicitis")
    assert extraction["medications"][0]["source_span"].startswith("Tab. Ceftriaxone")
    # a follow-up written as a relative phrase never becomes a date
    assert extraction["follow_ups"][1]["date"] is None
    assert any("follow_ups.date" in item for item in extraction["ambiguous_fields"])
    # unclear items are surfaced, not silently trusted
    assert any(item.startswith("medications[1].dosage") for item in extraction["ambiguous_fields"])
    assert "missing_information" in " ".join(extraction["ambiguous_fields"])


def test_confirmed_scan_flows_into_the_plan(client: TestClient, monkeypatch):
    _mock_gemini(monkeypatch)
    account = register(client)
    headers = auth(account["token"])
    scan = _scan(client, account).json()

    confirmed = client.post(
        f"/api/v1/discharges/{scan['record_id']}/extraction/confirm", headers=headers
    )
    assert confirmed.status_code == 200, confirmed.text
    created = confirmed.json()["created"]
    assert created["medications"] == 2
    assert created["follow_ups"] == 1  # only the appointment with a real date
    assert created["tasks"] == 1
    assert created["warnings"] == 1

    medicines = client.get("/api/v1/medications", headers=headers).json()
    assert medicines["total"] == 2


def test_not_configured_keeps_the_pages(client: TestClient, monkeypatch):
    _mock_gemini(monkeypatch, configured=False)
    account = register(client)
    resp = _scan(client, account)
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"].lower()

    records = client.get("/api/v1/discharges", headers=auth(account["token"])).json()
    assert records["total"] == 1
    detail = client.get(f"/api/v1/discharges/{records['items'][0]['id']}", headers=auth(account["token"])).json()
    assert detail["documents"][0]["extraction_status"] == "needs_manual"


def test_invalid_model_output_is_rejected(client: TestClient, monkeypatch):
    _mock_gemini(monkeypatch, "this is not json")
    account = register(client)
    resp = _scan(client, account)
    assert resp.status_code == 502

    _mock_gemini(monkeypatch, {"medications": "not a list"})
    resp = _scan(client, account)
    assert resp.status_code == 502


def test_provider_unavailable(client: TestClient, monkeypatch):
    def unavailable(pages, prompt):
        raise gemini.GeminiUnavailable("The document reader is busy right now.")

    monkeypatch.setattr(gemini, "is_configured", lambda: True)
    monkeypatch.setattr(gemini, "analyze_document", unavailable)
    account = register(client)
    assert _scan(client, account).status_code == 503


def test_upload_validation(client: TestClient, monkeypatch):
    _mock_gemini(monkeypatch)
    account = register(client)
    headers = auth(account["token"])

    # a phone photo (WebP) is accepted and converted server-side
    from tests.test_documents import make_webp

    webp = client.post(
        "/api/v1/scanner/scan",
        files=[("files", ("page.webp", make_webp(), "image/webp"))],
        headers=headers,
    )
    assert webp.status_code == 201, webp.text

    bad = client.post(
        "/api/v1/scanner/scan",
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
        headers=headers,
    )
    assert bad.status_code == 422

    spoofed = client.post(
        "/api/v1/scanner/scan",
        files=[("files", ("fake.png", make_pdf(), "image/png"))],
        headers=headers,
    )
    assert spoofed.status_code == 422

    no_files = client.post("/api/v1/scanner/scan", files=[], headers=headers)
    assert no_files.status_code == 422


def test_cannot_scan_into_another_patients_record(client: TestClient, db):
    owner = register(client)
    other = register(client)
    record = client.post(
        "/api/v1/discharges", json={"title": "Private"}, headers=auth(owner["token"])
    ).json()

    resp = _scan(client, other, record_id=record["id"])
    assert resp.status_code == 404


def test_caregiver_with_consent_can_scan(client: TestClient, db, monkeypatch):
    _mock_gemini(monkeypatch)
    patient = register(client)
    caregiver = register(client, role="caregiver")
    record = client.post(
        "/api/v1/discharges", json={"title": "Shared"}, headers=auth(patient["token"])
    ).json()

    assert _scan(client, caregiver, record_id=record["id"]).status_code == 404
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert _scan(client, caregiver, record_id=record["id"]).status_code == 201


def test_professional_can_scan_for_their_hospital(client: TestClient, db, monkeypatch):
    _mock_gemini(monkeypatch)
    hospital = create_hospital(db, "Square")
    professional = make_professional(client, db, hospital_id=hospital)
    patient = register(client)
    record = client.post(
        "/api/v1/discharges", json={"title": "Ward case"}, headers=auth(patient["token"])
    ).json()
    from app.models import DischargeRecord

    db.get(DischargeRecord, uuid.UUID(record["id"])).hospital_id = hospital
    db.commit()

    assert _scan(client, professional, record_id=record["id"]).status_code == 201
