"""Administration endpoint tests (Module L)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from seed_content import seed_guides
from tests.helpers import (
    auth,
    create_hospital,
    make_admin,
    make_professional,
    register,
)


def test_non_admin_is_forbidden(client: TestClient, db):
    patient = register(client)
    professional = make_professional(client, db)
    for path in ("/api/v1/admin/stats", "/api/v1/admin/users", "/api/v1/admin/settings"):
        assert client.get(path, headers=auth(patient["token"])).status_code == 403
        assert client.get(path, headers=auth(professional["token"])).status_code == 403


def test_user_list_search_and_no_secrets(client: TestClient, db):
    admin = make_admin(client, db)
    register(client, full_name="Karim Ahmed", email="karim@example.com")
    register(client, full_name="Fatima Khan", email="fatima@example.com")

    listing = client.get("/api/v1/admin/users", headers=auth(admin["token"]))
    assert listing.status_code == 200
    assert listing.json()["total"] >= 3
    assert "password" not in listing.text.lower()

    searched = client.get("/api/v1/admin/users?search=fatima", headers=auth(admin["token"])).json()
    assert searched["total"] == 1
    assert searched["items"][0]["email"] == "fatima@example.com"

    by_role = client.get("/api/v1/admin/users?role=system_admin", headers=auth(admin["token"])).json()
    assert all(item["role"] == "system_admin" for item in by_role["items"])


def test_user_patch_rules_and_session_revocation(client: TestClient, db):
    from app.models import AuthSession

    admin = make_admin(client, db)
    target = register(client, role="caregiver")

    # self-protection
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin['user']['id']}",
            json={"role": "patient"},
            headers=auth(admin["token"]),
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin['user']['id']}",
            json={"is_active": False},
            headers=auth(admin["token"]),
        ).status_code
        == 400
    )

    # invalid role
    assert (
        client.patch(
            f"/api/v1/admin/users/{target['user']['id']}",
            json={"role": "superuser"},
            headers=auth(admin["token"]),
        ).status_code
        == 422
    )

    # deactivation revokes sessions
    sessions_before = db.execute(
        select(AuthSession).where(AuthSession.user_id == uuid.UUID(target["user"]["id"]))
    ).scalars().all()
    assert sessions_before and all(s.revoked_at is None for s in sessions_before)

    patched = client.patch(
        f"/api/v1/admin/users/{target['user']['id']}",
        json={"is_active": False},
        headers=auth(admin["token"]),
    )
    assert patched.status_code == 200
    assert patched.json()["is_active"] is False

    db.expire_all()
    sessions_after = db.execute(
        select(AuthSession).where(AuthSession.user_id == uuid.UUID(target["user"]["id"]))
    ).scalars().all()
    assert all(s.revoked_at is not None for s in sessions_after)

    # the deactivated account can no longer log in
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": target["email"], "password": target["password"]},
        ).status_code
        == 403
    )


def test_hospital_crud(client: TestClient, db):
    admin = make_admin(client, db)
    headers = auth(admin["token"])

    created = client.post(
        "/api/v1/admin/hospitals",
        json={"name": "Chattogram General", "district": "Chattogram", "hospital_type": "government"},
        headers=headers,
    )
    assert created.status_code == 201
    hospital = created.json()

    invalid = client.post(
        "/api/v1/admin/hospitals",
        json={"name": "Bad Type", "hospital_type": "spaceship"},
        headers=headers,
    )
    assert invalid.status_code == 422

    updated = client.patch(
        f"/api/v1/admin/hospitals/{hospital['id']}", json={"phone": "+880312345678"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["phone"] == "+880312345678"

    listed = client.get("/api/v1/admin/hospitals?search=chattogram", headers=headers).json()
    assert listed["total"] == 1

    assert client.delete(f"/api/v1/admin/hospitals/{hospital['id']}", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/hospitals", headers=headers).json()["total"] == 0
    # double delete is a 404
    assert client.delete(f"/api/v1/admin/hospitals/{hospital['id']}", headers=headers).status_code == 404


def test_audit_log_filters_and_actor_join(client: TestClient, db):
    admin = make_admin(client, db)
    patient = register(client)
    client.post("/api/v1/tasks", json={"title": "Rest"}, headers=auth(patient["token"]))

    logs = client.get("/api/v1/admin/audit-logs?action=task.create", headers=auth(admin["token"]))
    assert logs.status_code == 200
    body = logs.json()
    assert body["total"] == 1
    entry = body["items"][0]
    assert entry["actor"]["email"] == patient["email"]
    assert entry["action"] == "task.create"

    by_actor = client.get(
        f"/api/v1/admin/audit-logs?actor_id={patient['user']['id']}", headers=auth(admin["token"])
    ).json()
    assert by_actor["total"] >= 1
    assert client.get("/api/v1/admin/audit-logs?action=nothing.happened", headers=auth(admin["token"])).json()["total"] == 0


def test_clinical_review_queue(client: TestClient, db):
    admin = make_admin(client, db)
    patient = register(client)
    from app.models import DischargeRecord

    record = DischargeRecord(
        patient_user_id=uuid.UUID(patient["user"]["id"]),
        title="Appendectomy",
        created_by=uuid.UUID(patient["user"]["id"]),
    )
    db.add(record)
    db.commit()
    record_id = str(record.id)

    from app.models import ExtractedDischargeData

    db.add(
        ExtractedDischargeData(
            discharge_record_id=uuid.UUID(record_id),
            version=1,
            is_current=True,
            extraction_source="manual",
            input_kind="manual_text",
            medications=[],
            follow_ups=[],
            investigations=[],
            instructions=[],
            warning_signs=[],
            missing_fields=["discharge_date"],
            ambiguous_fields=[],
            needs_review=True,
            created_by=uuid.UUID(patient["user"]["id"]),
        )
    )
    seed_guides(db)
    db.commit()

    queue = client.get("/api/v1/admin/clinical-reviews", headers=auth(admin["token"]))
    assert queue.status_code == 200
    items = queue.json()
    assert any(item["kind"] == "extraction" and item["record_id"] == record_id for item in items)
    assert sum(1 for item in items if item["kind"] == "guide") == 8

    only_guides = client.get("/api/v1/admin/clinical-reviews?status=in_review", headers=auth(admin["token"])).json()
    assert all(item["kind"] == "guide" for item in only_guides)


def test_settings_upsert_and_key_validation(client: TestClient, db):
    admin = make_admin(client, db)
    headers = auth(admin["token"])

    saved = client.put(
        "/api/v1/admin/settings/ai-interpretation-enabled",
        json={"value": {"enabled": True}, "description": "Toggle AI interpretation"},
        headers=headers,
    )
    assert saved.status_code == 200
    assert saved.json()["value"] == {"enabled": True}

    updated = client.put(
        "/api/v1/admin/settings/ai-interpretation-enabled", json={"value": {"enabled": False}}, headers=headers
    )
    assert updated.json()["value"] == {"enabled": False}

    assert client.put("/api/v1/admin/settings/Bad Key", json={"value": 1}, headers=headers).status_code == 400

    listed = client.get("/api/v1/admin/settings", headers=headers).json()
    assert [item["key"] for item in listed] == ["ai-interpretation-enabled"]


def test_notification_stats(client: TestClient, db):
    admin = make_admin(client, db)
    stats = client.get("/api/v1/admin/notifications/stats", headers=auth(admin["token"]))
    assert stats.status_code == 200
    assert stats.json() == {"by_status": {}, "by_type": {}}


def test_verify_professional(client: TestClient, db):
    admin = make_admin(client, db)
    hospital = create_hospital(db, "Square")
    professional = make_professional(client, db, hospital_id=None, verified=False)
    headers = auth(admin["token"])

    resp = client.post(
        f"/api/v1/admin/professionals/{professional['user']['id']}/verify",
        json={"hospital_id": str(hospital), "designation": "Consultant"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["professional_profile"]["is_verified"] is True
    assert body["professional_profile"]["hospital_id"] == str(hospital)

    # patients cannot be verified
    patient = register(client)
    bad = client.post(
        f"/api/v1/admin/professionals/{patient['user']['id']}/verify", json={}, headers=headers
    )
    assert bad.status_code == 400

    # unknown hospital
    unknown = client.post(
        f"/api/v1/admin/professionals/{professional['user']['id']}/verify",
        json={"hospital_id": str(uuid.uuid4())},
        headers=headers,
    )
    assert unknown.status_code == 404

    # professionals cannot verify themselves
    assert (
        client.post(
            f"/api/v1/admin/professionals/{professional['user']['id']}/verify",
            json={},
            headers=auth(professional["token"]),
        ).status_code
        == 403
    )


def test_stats_matches_overview(client: TestClient, db):
    admin = make_admin(client, db)
    stats = client.get("/api/v1/admin/stats", headers=auth(admin["token"]))
    overview = client.get("/api/v1/analytics/overview", headers=auth(admin["token"]))
    assert stats.status_code == 200
    assert stats.json()["users"]["total"] == overview.json()["users"]["total"]
