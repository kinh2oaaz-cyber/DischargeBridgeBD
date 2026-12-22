"""Clinical decision-support tests (DxGPT), provider always mocked."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import dxgpt
from tests.helpers import auth, create_hospital, create_patient, make_professional, register


def _fake_run(suggestions=None):
    async def run(description: str, *, timezone: str = "Asia/Dhaka", timeout=None):
        return {
            "suggestions": suggestions
            if suggestions is not None
            else [
                {
                    "diagnosis": "Community-acquired pneumonia",
                    "description": "Lung infection with fever and cough.",
                    "symptoms_in_common": ["fever", "cough"],
                    "symptoms_not_in_common": [],
                    "unexpected_extra": "ignored",
                },
                {"not_a_diagnosis": True},  # malformed entries are dropped
            ],
            "provider": "DxGPT (Fundación 29)",
        }

    return run


def test_patient_cannot_use_clinical_support(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "adult with fever and cough for five days"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 403


def test_unverified_professional_is_forbidden(client: TestClient, db):
    professional = make_professional(client, db, verified=False)
    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "adult with fever and cough for five days"},
        headers=auth(professional["token"]),
    )
    assert resp.status_code == 403


def test_verified_professional_gets_normalised_suggestions(client: TestClient, db, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_differential", _fake_run())
    hospital = create_hospital(db, "Square")
    professional = make_professional(client, db, hospital_id=hospital)
    patient = create_patient(client, db, hospital_id=hospital)

    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={
            "description": "35-year-old man with fever for five days and a dry cough",
            "record_id": patient["record_id"],
        },
        headers=auth(professional["token"]),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["provider"] == "DxGPT (Fundación 29)"
    assert body["reviewed"] is False
    assert "not a diagnosis" in body["disclaimer"]
    assert len(body["suggestions"]) == 1  # the malformed entry was dropped
    assert body["suggestions"][0]["diagnosis"] == "Community-acquired pneumonia"
    assert body["suggestions"][0]["symptoms_in_common"] == ["fever", "cough"]
    assert body["record_id"] == patient["record_id"]

    from sqlalchemy import select

    from app.models import AuditLog

    entry = db.execute(
        select(AuditLog).where(AuditLog.action == "clinical.differential_diagnosis")
    ).scalar_one()
    # the clinical text is never stored in the audit trail
    assert entry.after == {"provider": "DxGPT (Fundación 29)", "suggestions": 1}


def test_record_hospital_scope(client: TestClient, db, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_differential", _fake_run())
    hospital = create_hospital(db, "Square")
    other_hospital = create_hospital(db, "Evercare")
    professional = make_professional(client, db, hospital_id=hospital)
    other_professional = make_professional(client, db, hospital_id=other_hospital)
    patient = create_patient(client, db, hospital_id=hospital)

    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "fever and cough for five days", "record_id": patient["record_id"]},
        headers=auth(other_professional["token"]),
    )
    assert resp.status_code == 404
    # same hospital works
    ok = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "fever and cough for five days", "record_id": patient["record_id"]},
        headers=auth(professional["token"]),
    )
    assert ok.status_code == 200


def test_provider_unavailable_is_503(client: TestClient, db, monkeypatch):
    async def unavailable(description, *, timezone="Asia/Dhaka", timeout=None):
        raise dxgpt.DxGPTUnavailable("DxGPT did not answer in time")

    monkeypatch.setattr(dxgpt, "run_differential", unavailable)
    professional = make_professional(client, db)
    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "fever and cough for five days"},
        headers=auth(professional["token"]),
    )
    assert resp.status_code == 503


def test_provider_error_is_502(client: TestClient, db, monkeypatch):
    async def broken(description, *, timezone="Asia/Dhaka", timeout=None):
        raise dxgpt.DxGPTError("DxGPT rejected the subscription key")

    monkeypatch.setattr(dxgpt, "run_differential", broken)
    professional = make_professional(client, db)
    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "fever and cough for five days"},
        headers=auth(professional["token"]),
    )
    assert resp.status_code == 502


def test_empty_description_is_rejected(client: TestClient, db):
    professional = make_professional(client, db)
    resp = client.post(
        "/api/v1/clinical/differential-diagnosis",
        json={"description": "short"},
        headers=auth(professional["token"]),
    )
    assert resp.status_code == 422


def test_rate_limit(client: TestClient, db, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_differential", _fake_run())
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 1)
    professional = make_professional(client, db)
    headers = auth(professional["token"])
    body = {"description": "fever and cough for five days"}
    assert client.post("/api/v1/clinical/differential-diagnosis", json=body, headers=headers).status_code == 200
    assert client.post("/api/v1/clinical/differential-diagnosis", json=body, headers=headers).status_code == 429
