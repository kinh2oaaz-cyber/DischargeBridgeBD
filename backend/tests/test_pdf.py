"""Printable summary PDF tests (Stage 1, Feature 3)."""

from __future__ import annotations

import pdfplumber
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.helpers import auth, register
from tests.test_extraction import SAMPLE_DISCHARGE


def _record_with_plan(client: TestClient, account: dict) -> dict:
    headers = auth(account["token"])
    record = client.post(
        "/api/v1/discharges",
        json={"title": "Appendectomy", "hospital_name": "Dhaka Medical", "source_text": SAMPLE_DISCHARGE},
        headers=headers,
    ).json()
    assert client.post(f"/api/v1/discharges/{record['id']}/interpret", json={}, headers=headers).status_code == 200
    client.post(f"/api/v1/discharges/{record['id']}/extraction/confirm", headers=headers)
    return record


def _pdf_text(content: bytes) -> str:
    import io

    with pdfplumber.open(io.BytesIO(content)) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages)


def test_english_pdf(client: TestClient):
    account = register(client)
    record = _record_with_plan(client, account)

    resp = client.get(
        f"/api/v1/discharges/{record['id']}/summary.pdf?lang=en", headers=auth(account["token"])
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/pdf")
    assert "inline" in resp.headers["content-disposition"]
    assert resp.content.startswith(b"%PDF")

    text = _pdf_text(resp.content)
    assert "Discharge & Recovery Summary" in text
    assert account["user"]["full_name"] in text
    assert "Ceftriaxone" in text  # medicine from the source document
    assert "2026-01-13" in text  # follow-up date from the document


def test_bangla_pdf_renders(client: TestClient):
    account = register(client)
    record = _record_with_plan(client, account)

    resp = client.get(
        f"/api/v1/discharges/{record['id']}/summary.pdf?lang=bn", headers=auth(account["token"])
    )
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF")
    text = _pdf_text(resp.content)
    # Bengali heading is present (shaped text extracts the common words reliably)
    assert "সারাংশ" in text
    assert account["user"]["full_name"] in text  # Latin fallback inside the Bangla document
    assert len(text) > 200


def test_pdf_handles_missing_information(client: TestClient):
    account = register(client)
    record = client.post(
        "/api/v1/discharges", json={"title": "Bare record"}, headers=auth(account["token"])
    ).json()
    resp = client.get(
        f"/api/v1/discharges/{record['id']}/summary.pdf", headers=auth(account["token"])
    )
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF")


def test_pdf_authorization(client: TestClient):
    owner = register(client)
    other = register(client)
    record = _record_with_plan(client, owner)
    url = f"/api/v1/discharges/{record['id']}/summary.pdf"

    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth(other["token"])).status_code == 404


def test_pdf_section_filter_and_validation(client: TestClient):
    account = register(client)
    record = _record_with_plan(client, account)
    headers = auth(account["token"])

    filtered = client.get(
        f"/api/v1/discharges/{record['id']}/summary.pdf?sections=patient,warnings", headers=headers
    )
    assert filtered.status_code == 200
    text = _pdf_text(filtered.content)
    assert "Ceftriaxone" not in text  # medicines section was excluded

    assert (
        client.get(f"/api/v1/discharges/{record['id']}/summary.pdf?sections=made-up", headers=headers).status_code
        == 422
    )


def test_pdf_generation_is_audited(client: TestClient, db):
    from app.models import AuditLog

    account = register(client)
    record = _record_with_plan(client, account)
    client.get(f"/api/v1/discharges/{record['id']}/summary.pdf", headers=auth(account["token"]))
    entry = db.execute(
        select(AuditLog).where(AuditLog.action == "summary.pdf_generate")
    ).scalar_one()
    assert entry.entity_id == record["id"]
