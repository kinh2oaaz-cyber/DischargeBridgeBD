"""Recovery guide library tests (Module F)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from seed_content import seed_guides
from tests.helpers import auth, make_admin, make_professional, register


def _guide_payload(**overrides) -> dict:
    return {
        "slug": "test-guide",
        "category": "Recovery",
        "audience": "patient",
        "title_en": "Test guide",
        "title_bn": "পরীক্ষামূলক নির্দেশিকা",
        "description_en": "A short description",
        "description_bn": "ছোট বর্ণনা",
        "content_en": "## Heading\nSome content",
        "content_bn": "## শিরোনাম\nকিছু বিষয়বস্তু",
        "sources": [{"title": "WHO", "url": "https://www.who.int"}],
        **overrides,
    }


def test_seeded_guides_are_public_but_unapproved(client: TestClient, db):
    created, skipped = seed_guides(db)
    assert (created, skipped) == (8, 0)

    listing = client.get("/api/v1/guides")
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 8
    assert all(item["review_status"] == "in_review" for item in body["items"])

    detail = client.get("/api/v1/guides/dengue-recovery-after-discharge")
    assert detail.status_code == 200
    assert detail.json()["content_bn"]
    assert detail.json()["sources"][0]["title"].startswith("World Health")

    categories = client.get("/api/v1/guides/categories").json()
    assert sum(item["count"] for item in categories) == 8


def test_seeding_twice_does_not_duplicate(client: TestClient, db):
    seed_guides(db)
    created, skipped = seed_guides(db)
    assert (created, skipped) == (0, 8)
    assert client.get("/api/v1/guides").json()["total"] == 8


def test_draft_and_retired_guides_are_hidden(client: TestClient, db):
    from app.models import RecoveryGuide

    db.add(
        RecoveryGuide(
            slug="hidden-draft",
            category="Recovery",
            title_en="Draft",
            description_en="d",
            content_en="c",
            review_status="draft",
        )
    )
    db.add(
        RecoveryGuide(
            slug="hidden-retired",
            category="Recovery",
            title_en="Retired",
            description_en="d",
            content_en="c",
            review_status="retired",
        )
    )
    db.commit()

    assert client.get("/api/v1/guides").json()["total"] == 0
    assert client.get("/api/v1/guides/hidden-draft").status_code == 404
    assert client.get("/api/v1/guides/hidden-retired").status_code == 404


def test_search_and_unknown_slug(client: TestClient, db):
    seed_guides(db)
    found = client.get("/api/v1/guides?search=ডেঙ্গু").json()
    assert found["total"] >= 1
    assert any("dengue" in item["slug"] for item in found["items"])
    assert client.get("/api/v1/guides/does-not-exist").status_code == 404


def test_patient_cannot_create_guide(client: TestClient):
    account = register(client, role="patient")
    resp = client.post("/api/v1/guides", json=_guide_payload(), headers=auth(account["token"]))
    assert resp.status_code == 403


def test_professional_creates_and_reviews_guide(client: TestClient, db):
    professional = make_professional(client, db)
    headers = auth(professional["token"])

    created = client.post("/api/v1/guides", json=_guide_payload(), headers=headers)
    assert created.status_code == 201, created.text
    guide = created.json()
    assert guide["review_status"] == "draft"

    # drafts are not public yet
    assert client.get("/api/v1/guides/test-guide").status_code == 404

    # duplicate slug
    dup = client.post("/api/v1/guides", json=_guide_payload(), headers=headers)
    assert dup.status_code == 409

    # invalid slug format
    bad = client.post("/api/v1/guides", json=_guide_payload(slug="Not A Slug"), headers=headers)
    assert bad.status_code == 422

    # content edit writes a ClinicalReview
    edited = client.patch(
        f"/api/v1/guides/{guide['id']}",
        json={"content_en": "## Updated\nNew body"},
        headers=headers,
    )
    assert edited.status_code == 200

    approved = client.post(
        f"/api/v1/guides/{guide['id']}/review", json={"action": "approve"}, headers=headers
    )
    assert approved.status_code == 200
    assert approved.json()["review_status"] == "approved"
    assert approved.json()["last_reviewed_at"] is not None
    # now public
    assert client.get("/api/v1/guides/test-guide").status_code == 200

    from sqlalchemy import select

    from app.models import ClinicalReview

    actions = [
        row.action
        for row in db.execute(select(ClinicalReview).order_by(ClinicalReview.created_at)).scalars()
    ]
    assert actions == ["correct", "approve"]


def test_review_reject_and_comment(client: TestClient, db):
    professional = make_professional(client, db)
    headers = auth(professional["token"])
    guide = client.post("/api/v1/guides", json=_guide_payload(), headers=headers).json()

    commented = client.post(
        f"/api/v1/guides/{guide['id']}/review",
        json={"action": "comment", "comment": "Please add sources"},
        headers=headers,
    )
    assert commented.json()["review_status"] == "draft"

    approved = client.post(
        f"/api/v1/guides/{guide['id']}/review", json={"action": "approve"}, headers=headers
    ).json()
    assert approved["review_status"] == "approved"

    rejected = client.post(
        f"/api/v1/guides/{guide['id']}/review", json={"action": "reject"}, headers=headers
    ).json()
    assert rejected["review_status"] == "draft"


def test_unverified_professional_cannot_edit(client: TestClient, db):
    unverified = make_professional(client, db, verified=False)
    resp = client.post("/api/v1/guides", json=_guide_payload(), headers=auth(unverified["token"]))
    assert resp.status_code == 403


def test_admin_cannot_clinically_approve_a_guide(client: TestClient, db):
    admin = make_admin(client, db)
    professional = make_professional(client, db)
    guide = client.post(
        "/api/v1/guides", json=_guide_payload(), headers=auth(professional["token"])
    ).json()

    denied = client.post(
        f"/api/v1/guides/{guide['id']}/review", json={"action": "approve"}, headers=auth(admin["token"])
    )
    assert denied.status_code == 403
    # an administrator may still comment or retire
    commented = client.post(
        f"/api/v1/guides/{guide['id']}/review",
        json={"action": "comment", "comment": "Needs sources"},
        headers=auth(admin["token"]),
    )
    assert commented.status_code == 200


def test_retire_and_review_history(client: TestClient, db):
    professional = make_professional(client, db)
    headers = auth(professional["token"])
    guide = client.post("/api/v1/guides", json=_guide_payload(), headers=headers).json()

    client.post(f"/api/v1/guides/{guide['id']}/review", json={"action": "approve"}, headers=headers)
    assert client.get("/api/v1/guides/test-guide").status_code == 200

    retired = client.post(f"/api/v1/guides/{guide['id']}/review", json={"action": "retire"}, headers=headers)
    assert retired.status_code == 200
    assert retired.json()["review_status"] == "retired"
    assert client.get("/api/v1/guides/test-guide").status_code == 404

    history = client.get(f"/api/v1/guides/{guide['id']}/reviews", headers=headers).json()
    assert [entry["action"] for entry in history] == ["approve", "retire"]
    assert history[0]["reviewer_role"] == "professional"
    assert history[0]["content_version"] == 1
    assert history[1]["content_version"] == 2

    patient = register(client)
    assert (
        client.get(f"/api/v1/guides/{guide['id']}/reviews", headers=auth(patient["token"])).status_code == 403
    )
