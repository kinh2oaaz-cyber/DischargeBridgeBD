"""Recovery insights tests (Stage 4, Feature 1)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from tests.helpers import auth, grant_consent, register

FIXED = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


def _checkin(client: TestClient, account: dict, **payload) -> dict:
    resp = client.post(
        "/api/v1/recovery/checkins",
        json={"overall_feeling": 3, **payload},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _keys(data: dict) -> set[str]:
    return {item["key"] for item in data["observations"]}


def test_insufficient_data_is_reported_honestly(client: TestClient, db):
    from app.services.insights import build_insights

    account = register(client)
    data = build_insights(db, uuid.UUID(account["user"]["id"]), now=FIXED)
    assert "insufficient_checkins" in _keys(data)
    assert "no_recent_checkins" in _keys(data)
    # never a clinical claim
    assert "pain_decreased" not in _keys(data)
    assert data["disclaimer_key"] == "insights.disclaimer"


def test_pain_trend_from_real_checkins(client: TestClient, db):
    from app.services.insights import build_insights

    account = register(client)
    for score in (8, 5, 2):
        _checkin(client, account, pain_score=score)

    data = build_insights(db, uuid.UUID(account["user"]["id"]), now=datetime.now(timezone.utc))
    assert "pain_decreased" in _keys(data)
    assert "insufficient_checkins" not in _keys(data)


def test_repeated_symptoms_and_activity_counts(client: TestClient, db):
    from app.services.insights import build_insights

    account = register(client)
    _checkin(client, account, symptoms=[{"symptom_key": "fever", "severity": 5}])
    _checkin(client, account, symptoms=[{"symptom_key": "fever", "severity": 4}])
    client.post("/api/v1/tasks", json={"title": "Dressing"}, headers=auth(account["token"]))

    data = build_insights(db, uuid.UUID(account["user"]["id"]), now=datetime.now(timezone.utc))
    repeated = next(item for item in data["observations"] if item["key"] == "repeated_symptoms")
    assert repeated["params"]["symptoms"][0] == {"label": "Fever", "count": 2}
    assert data["counts"]["checkins"] == 2
    assert data["counts"]["tasks"] == 1


def test_date_window_excludes_old_records(client: TestClient, db):
    from app.models import SymptomCheckIn
    from app.services.insights import build_insights

    account = register(client)
    patient_id = uuid.UUID(account["user"]["id"])
    db.add(
        SymptomCheckIn(
            patient_user_id=patient_id,
            overall_feeling=3,
            pain_score=9,
            created_by=patient_id,
            created_at=FIXED - timedelta(days=60),
        )
    )
    db.commit()

    recent = build_insights(db, patient_id, days=30, now=FIXED)
    assert recent["counts"]["checkins"] == 0
    wider = build_insights(db, patient_id, days=90, now=FIXED)
    assert wider["counts"]["checkins"] == 1


def test_insights_endpoint_authorization(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    other = register(client)
    url = f"/api/v1/recovery/insights?patient_id={patient['user']['id']}"

    assert client.get(url, headers=auth(other["token"])).status_code == 404
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 404
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 200

    own = client.get("/api/v1/recovery/insights", headers=auth(patient["token"]))
    assert own.status_code == 200
    assert {"days", "from", "to", "counts", "observations"} <= set(own.json())
