"""Authentication & session tests (Module A)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from tests.helpers import DEFAULT_PASSWORD, auth, register, unique_email


def test_health(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers.get("X-Request-ID")


def test_ready_reports_database(client: TestClient):
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["database"] == "connected"
    assert body["ai_provider_configured"] is False


def test_register_patient_returns_token_and_profile(client: TestClient, db):
    account = register(client, role="patient")
    assert account["user"]["role"] == "patient"
    # patient profile auto-created
    import uuid as _uuid

    from app.models import PatientProfile

    profile = db.get(PatientProfile, _uuid.UUID(account["user"]["id"]))
    assert profile is not None
    assert profile.primary_language == "en"


def test_register_rejects_duplicate_email(client: TestClient):
    email = unique_email("dup")
    register(client, email=email)
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": DEFAULT_PASSWORD, "full_name": "Dup"},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "email_taken"


def test_register_rejects_weak_password(client: TestClient):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": unique_email(), "password": "short", "full_name": "Weak"},
    )
    assert resp.status_code == 422


def test_register_rejects_invalid_email(client: TestClient):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": DEFAULT_PASSWORD, "full_name": "Nope"},
    )
    assert resp.status_code == 422


def test_register_rejects_admin_role_escalation(client: TestClient):
    """Only patient/caregiver self-registration is allowed."""
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": unique_email(),
            "password": DEFAULT_PASSWORD,
            "full_name": "Escalator",
            "role": "system_admin",
        },
    )
    assert resp.status_code == 422


def test_login_wrong_password(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": "wrong-password-123"},
    )
    assert resp.status_code == 401
    assert "detail" in resp.json()


def test_me_requires_authentication(client: TestClient):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer bogus"}).status_code == 401


def test_me_returns_profile(client: TestClient):
    account = register(client)
    resp = client.get("/api/v1/auth/me", headers=auth(account["token"]))
    assert resp.status_code == 200
    assert resp.json()["email"] == account["email"]


def test_refresh_rotates_and_logout_revokes(client: TestClient):
    register(client)
    assert "dbbridge_refresh" in client.cookies

    refresh = client.post("/api/v1/auth/refresh")
    assert refresh.status_code == 200
    assert "access_token" in refresh.json()

    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_password_change_invalidates_other_sessions(client: TestClient):
    account = register(client)
    # second device
    other = TestClient(client.app)
    other.post(
        "/api/v1/auth/login", json={"email": account["email"], "password": account["password"]}
    )

    resp = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": account["password"], "new_password": "new-password-456"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 200
    new_token = resp.json()["access_token"]
    # the old access token still decodes until expiry, but the other device's
    # refresh session must be revoked
    assert other.post("/api/v1/auth/refresh").status_code == 401
    # and the old password no longer works
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": account["email"], "password": account["password"]},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": account["email"], "password": "new-password-456"},
        ).status_code
        == 200
    )
    assert new_token


def test_password_reset_flow(client: TestClient, db):

    from app.core.security import hash_token
    from app.models import PasswordResetToken

    account = register(client)
    resp = client.post("/api/v1/auth/password/forgot", json={"email": account["email"]})
    assert resp.status_code == 200
    # never reveals whether the account exists
    assert "email_delivery" in resp.json()

    # No SMTP configured in tests -> delivery must not be claimed as sent
    assert resp.json()["email_delivery"] == "unconfigured"

    # grab the token we stored (delivery is unavailable, so test directly)
    from sqlalchemy import select

    row = db.execute(select(PasswordResetToken)).scalars().first()
    assert row is not None
    # recover raw token is impossible (only hash stored) — instead verify hash works
    assert len(row.token_hash) == 64

    # reset with a wrong token fails
    bad = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "x" * 32, "new_password": "another-pass-99"},
    )
    assert bad.status_code == 400

    # simulate a valid token by inserting one we know
    from datetime import timedelta

    from app.models import User, utcnow

    raw = "known-reset-token-value-1234567890"
    user = db.execute(select(User).where(User.email == account["email"])).scalar_one()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(hours=1),
        )
    )
    db.commit()

    ok = client.post(
        "/api/v1/auth/password/reset",
        json={"token": raw, "new_password": "reset-pass-12345"},
    )
    assert ok.status_code == 200
    assert client.post(
        "/api/v1/auth/login", json={"email": account["email"], "password": "reset-pass-12345"}
    ).status_code == 200

    # token is single-use
    again = client.post(
        "/api/v1/auth/password/reset",
        json={"token": raw, "new_password": "reset-pass-56789"},
    )
    assert again.status_code == 400


def test_auth_rate_limit(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_PER_MINUTE", 3)
    email = unique_email("rate")
    for _ in range(3):
        client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": DEFAULT_PASSWORD, "full_name": "Rate"},
        )
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": DEFAULT_PASSWORD, "full_name": "Rate"},
    )
    assert resp.status_code == 429


def test_security_headers_present(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "no-referrer"


def test_professional_cannot_self_register(client: TestClient):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": unique_email(),
            "password": DEFAULT_PASSWORD,
            "full_name": "Sneaky",
            "role": "professional",
        },
    )
    assert resp.status_code == 422


def test_login_returns_cookie_not_in_body(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/auth/login", json={"email": account["email"], "password": account["password"]}
    )
    assert resp.status_code == 200
    body = resp.text
    # the refresh token must never appear in the response body
    refresh = client.cookies.get("dbbridge_refresh")
    assert refresh is not None
    assert refresh not in body
