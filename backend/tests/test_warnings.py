"""Warning rules, deterministic evaluation and warning events (Module G)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from seed_content import seed_warning_rules
from tests.helpers import auth, grant_consent, make_admin, make_professional, register

DISCLAIMER = (
    "This is an educational check based on documented warning signs, not a diagnosis. "
    "If you feel this is an emergency, call 999 immediately."
)


def _approved_rule(db, **overrides):
    from app.models import WarningRule

    values = {
        "code": f"test-rule-{uuid.uuid4().hex[:8]}",
        "category": "general",
        "level": "emergency",
        "title_en": "Chest pain",
        "title_bn": "বুকে ব্যথা",
        "description_en": "Chest pain can be serious.",
        "description_bn": "বুকে ব্যথা গুরুতর হতে পারে।",
        "action_en": "Call 999 now.",
        "action_bn": "এখনই ৯৯৯-এ কল করুন।",
        "patterns": ["chest pain", "বুকে ব্যথা"],
        "source_reference": "Test reference",
        "review_status": "approved",
        "is_active": True,
    }
    values.update(overrides)
    rule = WarningRule(**values)
    db.add(rule)
    db.commit()
    return rule


def test_rules_hide_unapproved_by_default(client: TestClient, db):
    seed_warning_rules(db)
    # every seeded rule is in_review (honest: no clinical sign-off yet)
    assert client.get("/api/v1/warnings/rules").json() == []

    _approved_rule(db)
    listed = client.get("/api/v1/warnings/rules").json()
    assert len(listed) == 1
    assert listed[0]["title_bn"] == "বুকে ব্যথা"


def test_include_unapproved_is_admin_only(client: TestClient, db):
    seed_warning_rules(db)
    assert client.get("/api/v1/warnings/rules?include_unapproved=true").status_code == 403

    admin = make_admin(client, db)
    resp = client.get("/api/v1/warnings/rules?include_unapproved=true", headers=auth(admin["token"]))
    assert resp.status_code == 200
    assert len(resp.json()) >= 10


def test_seeded_rules_are_valid_and_bilingual(db):
    from app.models import WarningRule

    created, _ = seed_warning_rules(db)
    assert created == 18
    rules = db.execute(select(WarningRule)).scalars().all()
    assert all(rule.title_bn for rule in rules)
    assert all(rule.action_bn for rule in rules)
    assert sum(1 for rule in rules if rule.level == "emergency") >= 4
    # patterns compile
    import re

    for rule in rules:
        for pattern in rule.patterns:
            re.compile(pattern)

    # idempotent
    assert seed_warning_rules(db) == (0, 18)


def test_evaluate_matches_approved_rules(client: TestClient, db):
    _approved_rule(db)
    account = register(client)
    resp = client.post(
        "/api/v1/warnings/evaluate",
        json={"text": "I have severe chest pain and sweating"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["emergency"] is True
    assert body["matches"][0]["reviewed"] is True
    assert body["disclaimer"] == DISCLAIMER
    assert body["unreviewed"] is False


def test_evaluate_no_match(client: TestClient, db):
    _approved_rule(db)
    account = register(client)
    body = client.post(
        "/api/v1/warnings/evaluate", json={"text": "I feel fine today"}, headers=auth(account["token"])
    ).json()
    assert body["matches"] == []
    assert body["emergency"] is False


def test_evaluate_falls_back_to_unreviewed_rules(client: TestClient, db):
    seed_warning_rules(db)
    account = register(client)
    body = client.post(
        "/api/v1/warnings/evaluate",
        json={"text": "chest pain and cannot breathe"},
        headers=auth(account["token"]),
    ).json()
    assert body["unreviewed"] is True
    assert body["emergency"] is True
    codes = {match["code"] for match in body["matches"]}
    assert "emergency-chest-pain" in codes
    assert all(match["reviewed"] is False for match in body["matches"])


def test_evaluate_requires_auth_and_rate_limit(client: TestClient, monkeypatch):
    assert client.post("/api/v1/warnings/evaluate", json={"text": "x"}).status_code == 401

    account = register(client)
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 3)
    for _ in range(3):
        assert (
            client.post(
                "/api/v1/warnings/evaluate", json={"text": "fever"}, headers=auth(account["token"])
            ).status_code
            == 200
        )
    assert (
        client.post(
            "/api/v1/warnings/evaluate", json={"text": "fever"}, headers=auth(account["token"])
        ).status_code
        == 429
    )


def test_emergency_guidance_fallback_and_approved(client: TestClient, db):
    fallback = client.get("/api/v1/emergency-guidance")
    assert fallback.status_code == 200
    assert "999" in fallback.json()["body_en"]
    assert "৯৯৯" in fallback.json()["body_bn"]

    _approved_rule(db, action_en="Call 999 and chew nothing.")
    approved = client.get("/api/v1/emergency-guidance").json()
    assert "Call 999" in approved["body_en"]

    # alias under /warnings also works
    assert client.get("/api/v1/warnings/emergency-guidance").status_code == 200


def test_warning_event_lifecycle(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    created = client.post(
        "/api/v1/warnings",
        json={"title": "Fever", "description": "38.5 C since morning", "level": "contact_professional"},
        headers=headers,
    )
    assert created.status_code == 201
    event = created.json()
    assert event["status"] == "open"

    acknowledged = client.post(f"/api/v1/warnings/{event['id']}/acknowledge", headers=headers)
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"

    resolved = client.post(
        f"/api/v1/warnings/{event['id']}/resolve", json={"notes": "Fever settled"}, headers=headers
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["notes"] == "Fever settled"

    assert client.post(f"/api/v1/warnings/{event['id']}/resolve", json={}, headers=headers).status_code == 409

    listed = client.get("/api/v1/warnings", headers=headers).json()
    assert listed["total"] == 1


def test_warning_event_validation_and_isolation(client: TestClient):
    account = register(client)
    other = register(client)
    bad = client.post(
        "/api/v1/warnings",
        json={"title": "X", "level": "very bad"},
        headers=auth(account["token"]),
    )
    assert bad.status_code == 422

    event = client.post(
        "/api/v1/warnings", json={"title": "Pain"}, headers=auth(account["token"])
    ).json()
    assert (
        client.post(f"/api/v1/warnings/{event['id']}/acknowledge", headers=auth(other["token"])).status_code
        == 404
    )


def test_caregiver_with_consent_sees_events(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    event = client.post(
        "/api/v1/warnings", json={"title": "Dizziness"}, headers=auth(patient["token"])
    ).json()

    assert client.get("/api/v1/warnings", headers=auth(caregiver["token"])).json()["total"] == 0
    grant_consent(client, patient, caregiver, scopes=["discharges"])
    assert client.get("/api/v1/warnings", headers=auth(caregiver["token"])).json()["total"] == 1
    assert (
        client.post(
            f"/api/v1/warnings/{event['id']}/acknowledge", headers=auth(caregiver["token"])
        ).status_code
        == 200
    )


def test_warning_rule_approval_requires_a_clinician(client: TestClient, db):
    from app.models import WarningRule

    seed_warning_rules(db)
    rule = db.execute(select(WarningRule)).scalars().first()
    admin = make_admin(client, db)
    professional = make_professional(client, db)

    url = f"/api/v1/warnings/rules/{rule.id}/review"
    # an administrator can never clinically approve a rule
    assert client.post(url, json={"action": "approve"}, headers=auth(admin["token"])).status_code == 403

    approved = client.post(url, json={"action": "approve", "comment": "Checked against local guidance"}, headers=auth(professional["token"]))
    assert approved.status_code == 200, approved.text
    assert approved.json()["review_status"] == "approved"
    # approved rules are now served publicly
    assert any(item["code"] == rule.code for item in client.get("/api/v1/warnings/rules").json())

    history = client.get(f"/api/v1/warnings/rules/{rule.id}/reviews", headers=auth(professional["token"])).json()
    assert history[0]["action"] == "approve"
    assert history[0]["reviewer_role"] == "professional"
    assert history[0]["content_version"] == 1


def test_warning_rule_reject_and_retire(client: TestClient, db):
    from app.models import WarningRule

    seed_warning_rules(db)
    rule = db.execute(select(WarningRule)).scalars().first()
    professional = make_professional(client, db)
    headers = auth(professional["token"])
    url = f"/api/v1/warnings/rules/{rule.id}/review"

    rejected = client.post(url, json={"action": "reject", "comment": "Needs a source"}, headers=headers)
    assert rejected.json()["review_status"] == "draft"

    retired = client.post(url, json={"action": "retire"}, headers=headers)
    assert retired.json()["review_status"] == "retired"
    assert client.get("/api/v1/warnings/rules").json() == []

    patient = register(client)
    assert client.post(url, json={"action": "approve"}, headers=auth(patient["token"])).status_code == 403
