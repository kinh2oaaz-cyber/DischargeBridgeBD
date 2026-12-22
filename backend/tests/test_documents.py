"""Document upload, validation, download and deletion tests."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from tests.helpers import auth, grant_consent, register


def make_pdf(text: str = "Discharge Summary\nDhaka Medical College Hospital") -> bytes:
    """Build a tiny valid PDF with a real text layer (no writer dependency)."""
    stream_lines = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    for line in text.split("\n"):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_lines.append(f"({escaped}) Tj T*")
    stream_lines.append("ET")
    stream = "\n".join(stream_lines).encode("latin-1", "replace")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF"
    ).encode()
    return bytes(out)


def make_png() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (24, 24), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def make_webp() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (24, 24), "white").save(buffer, format="WEBP")
    return buffer.getvalue()


def _record(client: TestClient, account: dict) -> dict:
    resp = client.post("/api/v1/discharges", json={"title": "Uploads"}, headers=auth(account["token"]))
    assert resp.status_code == 201
    return resp.json()


def _upload(client: TestClient, record_id: str, token: str, name: str, data: bytes, content_type: str):
    return client.post(
        f"/api/v1/discharges/{record_id}/documents",
        files={"file": (name, data, content_type)},
        headers=auth(token),
    )


def test_upload_pdf_and_png(client: TestClient):
    account = register(client)
    record = _record(client, account)

    pdf = _upload(client, record["id"], account["token"], "summary.pdf", make_pdf(), "application/pdf")
    assert pdf.status_code == 201, pdf.text
    assert pdf.json()["content_type"] == "application/pdf"
    assert pdf.json()["original_filename"] == "summary.pdf"
    assert len(pdf.json()["sha256"]) == 64

    png = _upload(client, record["id"], account["token"], "scan.png", make_png(), "image/png")
    assert png.status_code == 201

    listed = client.get(
        f"/api/v1/discharges/{record['id']}/documents", headers=auth(account["token"])
    ).json()
    assert len(listed) == 2


def test_upload_rejects_bad_types(client: TestClient):
    account = register(client)
    record = _record(client, account)
    token = account["token"]

    assert _upload(client, record["id"], token, "notes.txt", b"hello", "text/plain").status_code == 422
    # declared as PNG but is really a PDF
    assert _upload(client, record["id"], token, "fake.png", make_pdf(), "image/png").status_code == 422
    # PNG magic bytes but garbage content (Pillow cannot decode it)
    bogus = b"\x89PNG\r\n\x1a\n" + b"not really an image"
    assert _upload(client, record["id"], token, "broken.png", bogus, "image/png").status_code == 422
    assert _upload(client, record["id"], token, "empty.pdf", b"", "application/pdf").status_code == 422


def test_upload_size_limit(client: TestClient, monkeypatch):
    account = register(client)
    record = _record(client, account)
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)
    resp = _upload(client, record["id"], account["token"], "big.pdf", make_pdf("a" * 100), "application/pdf")
    assert resp.status_code == 413


def test_download_and_access(client: TestClient):
    owner = register(client)
    caregiver = register(client, role="caregiver")
    record = _record(client, owner)
    doc = _upload(
        client, record["id"], owner["token"], "my summary.pdf", make_pdf("Hello"), "application/pdf"
    ).json()

    url = f"/api/v1/discharges/{record['id']}/documents/{doc['id']}/download"
    resp = client.get(url, headers=auth(owner["token"]))
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF")
    from urllib.parse import unquote

    assert "my summary.pdf" in unquote(resp.headers["content-disposition"])

    # caregiver without consent cannot see it
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 404
    grant_consent(client, owner, caregiver, scopes=["discharges"])
    assert client.get(url, headers=auth(caregiver["token"])).status_code == 200


def test_delete_document_removes_file(client: TestClient, db):
    from app.models import DischargeDocument

    account = register(client)
    record = _record(client, account)
    doc = _upload(
        client, record["id"], account["token"], "x.pdf", make_pdf("Content"), "application/pdf"
    ).json()
    row = db.get(DischargeDocument, __import__("uuid").UUID(doc["id"]))
    stored = Path(row.stored_path)
    assert stored.is_file()

    resp = client.delete(
        f"/api/v1/discharges/{record['id']}/documents/{doc['id']}", headers=auth(account["token"])
    )
    assert resp.status_code == 200
    assert not stored.exists()
    assert (
        client.delete(
            f"/api/v1/discharges/{record['id']}/documents/{doc['id']}", headers=auth(account["token"])
        ).status_code
        == 404
    )
    assert client.get(
        f"/api/v1/discharges/{record['id']}/documents", headers=auth(account["token"])
    ).json() == []


def test_document_belongs_to_record(client: TestClient):
    account = register(client)
    first = _record(client, account)
    second = _record(client, account)
    doc = _upload(
        client, first["id"], account["token"], "x.pdf", make_pdf(), "application/pdf"
    ).json()
    # using the document id under another record is a 404
    assert (
        client.get(
            f"/api/v1/discharges/{second['id']}/documents/{doc['id']}/download",
            headers=auth(account["token"]),
        ).status_code
        == 404
    )


def test_phone_photo_formats_are_converted_to_jpeg(client: TestClient):
    account = register(client)
    record = _record(client, account)

    webp = _upload(client, record["id"], account["token"], "photo.webp", make_webp(), "image/webp")
    assert webp.status_code == 201, webp.text
    # the database only stores PDF/JPEG/PNG, so the photo is normalised
    assert webp.json()["content_type"] == "image/jpeg"

    # a bogus file declared as HEIC is still rejected
    bad = _upload(client, record["id"], account["token"], "fake.heic", b"not an image", "image/heic")
    assert bad.status_code == 422
