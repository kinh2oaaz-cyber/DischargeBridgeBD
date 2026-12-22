"""Shared helpers for endpoint tests (registration, auth, factories)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

DEFAULT_PASSWORD = "password123"


def unique_email(prefix: str = "user") -> str:
    # example.com is a reserved-but-valid domain accepted by email-validator.
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def register(
    client: TestClient,
    *,
    role: str = "patient",
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    full_name: str | None = None,
    locale: str = "en",
) -> dict:
    """Register a user and return the token payload."""
    email = email or unique_email(role)
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name or f"Test {role}",
            "role": role,
            "locale": locale,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return {
        "token": body["access_token"],
        "user": body["user"],
        "email": email,
        "password": password,
    }


def login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_hospital(db, name: str = "Test Hospital", district: str = "Dhaka") -> uuid.UUID:
    """Create a hospital row directly and return its id."""
    from app.models import Hospital

    hospital = Hospital(name=name, district=district)
    db.add(hospital)
    db.commit()
    return hospital.id


def make_professional(
    client: TestClient,
    db,
    *,
    hospital_id: uuid.UUID | None = None,
    verified: bool = True,
) -> dict:
    """Create a professional user with a (optionally verified) profile.

    Self-registration only allows patient/caregiver, so the account is created
    as a patient and promoted in the database (the role is read live from the
    DB on every request, never from the token).
    """
    from app.models import ProfessionalProfile, User

    account = register(client, role="patient")
    user = db.get(User, uuid.UUID(account["user"]["id"]))
    user.role = "professional"
    profile = ProfessionalProfile(
        user_id=user.id,
        hospital_id=hospital_id,
        is_verified=verified,
        license_number=f"LIC-{uuid.uuid4().hex[:8]}",
        designation="Consultant",
    )
    db.add(profile)
    db.commit()
    account["user"]["role"] = "professional"
    return account


def make_admin(client: TestClient, db) -> dict:
    """Create a system administrator account (promoted in the database)."""
    from app.models import User

    account = register(client, role="patient")
    user = db.get(User, uuid.UUID(account["user"]["id"]))
    user.role = "system_admin"
    db.commit()
    account["user"]["role"] = "system_admin"
    return account


def create_patient(client: TestClient, db, *, hospital_id: uuid.UUID | None = None,
                   discharged_on=None, title: str = "Appendectomy") -> dict:
    """Register a patient and (optionally) give them a discharge record."""
    from app.models import DischargeRecord

    account = register(client, role="patient")
    if hospital_id is not None:
        record = DischargeRecord(
            patient_user_id=uuid.UUID(account["user"]["id"]),
            hospital_id=hospital_id,
            title=title,
            discharged_on=discharged_on,
            created_by=uuid.UUID(account["user"]["id"]),
        )
        db.add(record)
        db.commit()
        account["record_id"] = str(record.id)
    return account


def grant_consent(client: TestClient, patient: dict, caregiver: dict, scopes: list[str] | None = None) -> str:
    """Invite a caregiver and have them accept. Returns the consent id."""
    scopes = scopes or ["discharges", "medications", "followups", "tasks", "guides"]
    resp = client.post(
        "/api/v1/consents",
        json={"caregiver_email": caregiver["email"], "scopes": scopes},
        headers=auth(patient["token"]),
    )
    assert resp.status_code == 201, resp.text
    consent_id = resp.json()["id"]
    accepted = client.post(f"/api/v1/consents/{consent_id}/accept", headers=auth(caregiver["token"]))
    assert accepted.status_code == 200, accepted.text
    return consent_id
