"""Security-focused tests: CORS, cookies, tokens, enumeration and rate limits."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import clear_rate_limits
from tests.helpers import auth, make_admin, register


def test_cors_allows_only_configured_origins(client: TestClient):
    allowed = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed.headers.get("access-control-allow-credentials") == "true"

    rejected = client.options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in rejected.headers


def test_refresh_cookie_is_httponly_and_scoped(client: TestClient):
    account = register(client)
    login = client.post(
        "/api/v1/auth/login", json={"email": account["email"], "password": account["password"]}
    )
    assert login.status_code == 200
    set_cookie = login.headers.get("set-cookie", "").lower()
    assert "dbbridge_refresh=" in set_cookie
    assert "httponly" in set_cookie
    assert "path=/api/v1/auth" in set_cookie
    assert "samesite=lax" in set_cookie
    # Secure is only set in production (local development is plain http)
    assert "secure" not in set_cookie
    # the refresh token itself is never in the JSON body
    assert "refresh" not in login.text.lower()


def test_tampered_access_token_is_rejected(client: TestClient):
    account = register(client)
    token = account["token"]
    tampered = token.rsplit(".", 1)[0] + ".AAAAAAAAAAAAAAAAAAAAAAAA"
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401


def test_deactivated_user_token_stops_working(client: TestClient, db):
    from app.models import User

    account = register(client)
    user = db.get(User, uuid.UUID(account["user"]["id"]))
    user.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me", headers=auth(account["token"])).status_code == 401


def test_404_for_foreign_rows_and_403_for_staff_endpoints(client: TestClient):
    owner = register(client)
    other = register(client)
    record = client.post(
        "/api/v1/discharges", json={"title": "Private"}, headers=auth(owner["token"])
    ).json()

    # existence is hidden
    assert client.get(f"/api/v1/discharges/{record['id']}", headers=auth(other["token"])).status_code == 404
    # role violations are explicit
    assert client.get("/api/v1/admin/users", headers=auth(other["token"])).status_code == 403
    assert client.get("/api/v1/analytics/overview", headers=auth(other["token"])).status_code == 403


def test_password_hashes_never_leave_the_server(client: TestClient, db):
    account = register(client)
    admin = make_admin(client, db)
    responses = [
        client.get("/api/v1/auth/me", headers=auth(account["token"])).text,
        client.get("/api/v1/admin/users", headers=auth(admin["token"])).text,
        client.get(
            f"/api/v1/admin/users?search={account['email']}", headers=auth(admin["token"])
        ).text,
    ]
    for body in responses:
        assert "password_hash" not in body
        assert "$2b$" not in body


def test_search_input_cannot_inject_sql(client: TestClient, db):
    admin = make_admin(client, db)
    register(client, full_name="Innocent User")
    injected = client.get(
        "/api/v1/admin/users?search=' OR 1=1 --", headers=auth(admin["token"])
    )
    assert injected.status_code == 200
    assert injected.json()["total"] == 0


def test_stored_document_paths_cannot_escape_the_storage_root():
    from app.services.documents import resolve_stored_path

    for bad in (r"C:\Windows\win.ini", "/etc/passwd", "../outside.pdf"):
        try:
            resolve_stored_path(bad)
        except FileNotFoundError:
            pass
        else:  # pragma: no cover - would be a real vulnerability
            raise AssertionError(f"path escaped the storage root: {bad}")


def test_general_api_rate_limit(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "API_RATE_LIMIT_PER_MINUTE", 2)
    clear_rate_limits()
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 200
    limited = client.get("/api/v1/health")
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After") == "60"
    assert limited.json()["code"] == "rate_limited"
