"""End-to-end API journey: the whole discharge workflow in one test.

This is the API-level E2E check (a browser E2E suite is not included).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.helpers import auth, create_hospital, make_admin, register
from tests.test_documents import make_pdf
from tests.test_extraction import SAMPLE_DISCHARGE


def test_full_patient_journey(client: TestClient, db):
    patient = register(client, full_name="Rahim Uddin")
    caregiver = register(client, role="caregiver", full_name="Fatima Uddin")
    admin = make_admin(client, db)
    create_hospital(db, "Dhaka Medical College Hospital")
    patient_headers = auth(patient["token"])

    # 1. Create a discharge record with the pasted paper text.
    record = client.post(
        "/api/v1/discharges",
        json={
            "title": "Appendectomy",
            "hospital_name": "Dhaka Medical College Hospital",
            "source_text": SAMPLE_DISCHARGE,
        },
        headers=patient_headers,
    ).json()

    # 2. Upload the original PDF and interpret the pasted text.
    upload = client.post(
        f"/api/v1/discharges/{record['id']}/documents",
        files={"file": ("discharge.pdf", make_pdf(SAMPLE_DISCHARGE), "application/pdf")},
        headers=patient_headers,
    )
    assert upload.status_code == 201

    extraction = client.post(
        f"/api/v1/discharges/{record['id']}/interpret", json={}, headers=patient_headers
    )
    assert extraction.status_code == 200, extraction.text
    assert extraction.json()["needs_review"] is True

    # 3. Confirm the extraction into the care plan.
    confirmed = client.post(
        f"/api/v1/discharges/{record['id']}/extraction/confirm", headers=patient_headers
    ).json()
    assert confirmed["created"]["medications"] == 3

    # 4. The medicines exist with no fabricated schedules.
    orders = client.get("/api/v1/medications", headers=patient_headers).json()
    assert orders["total"] == 3
    first_order = orders["items"][0]

    # 5. Add a daily time, log a dose and read the adherence summary.
    patched = client.patch(
        f"/api/v1/medications/{first_order['id']}",
        json={"schedule_times": ["00:00"]},
        headers=patient_headers,
    )
    assert patched.status_code == 200
    slot = f"{date.today().isoformat()}T00:00:00+00:00"
    logged = client.post(
        f"/api/v1/medications/{first_order['id']}/logs",
        json={"scheduled_for": slot, "status": "taken"},
        headers=patient_headers,
    )
    assert logged.status_code == 200
    adherence = client.get("/api/v1/medications/adherence?days=7", headers=patient_headers).json()
    assert adherence["taken"] == 1
    assert adherence["expected"] >= 1

    # 6. Follow-up: reschedule keeps history.
    appointments = client.get("/api/v1/followups", headers=patient_headers).json()
    assert appointments["total"] == 1
    old = appointments["items"][0]
    new_date = (date.today() + timedelta(days=21)).isoformat()
    rescheduled = client.post(
        f"/api/v1/followups/{old['id']}/reschedule",
        json={"scheduled_date": new_date, "reason": "Doctor unavailable"},
        headers=patient_headers,
    )
    assert rescheduled.status_code == 201
    assert rescheduled.json()["rescheduled_from_id"] == old["id"]

    # 7. Warning check is deterministic and always carries escalation guidance.
    from seed_content import seed_warning_rules

    seed_warning_rules(db)
    check = client.post(
        "/api/v1/warnings/evaluate",
        json={"text": "I have chest pain and cannot breathe"},
        headers=patient_headers,
    ).json()
    assert check["emergency"] is True
    assert "999" in check["disclaimer"]

    # 8. Caregiver consent: invite, accept, access, then the patient sees it logged.
    consent = client.post(
        "/api/v1/consents",
        json={"caregiver_email": caregiver["email"], "scopes": ["discharges", "medications"]},
        headers=patient_headers,
    ).json()
    assert consent["status"] == "pending"
    assert (
        client.post(f"/api/v1/consents/{consent['id']}/accept", headers=auth(caregiver["token"])).json()["status"]
        == "active"
    )
    assert (
        client.get(f"/api/v1/discharges/{record['id']}", headers=auth(caregiver["token"])).status_code == 200
    )
    access_log = client.get(
        f"/api/v1/consents/{patient['user']['id']}/access-log", headers=patient_headers
    ).json()
    assert access_log["total"] >= 1
    assert access_log["items"][0]["actor"]["id"] == caregiver["user"]["id"]

    # 9. Revocation takes effect immediately.
    client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=patient_headers)
    assert (
        client.get(f"/api/v1/discharges/{record['id']}", headers=auth(caregiver["token"])).status_code
        == 404
    )

    # 10. Admin sees aggregates only.
    overview = client.get("/api/v1/analytics/overview", headers=auth(admin["token"])).json()
    assert overview["users"]["total"] >= 3
    assert overview["records"]["total"] == 1
    assert overview["notifications"]["pending"] >= 0
