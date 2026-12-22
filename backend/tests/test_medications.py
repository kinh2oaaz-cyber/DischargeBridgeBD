"""Medication order, schedule, log and adherence tests (Module D)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from tests.helpers import auth, grant_consent, register


def _create_order(client: TestClient, account: dict, **overrides) -> dict:
    payload = {
        "name": "Amoxicillin",
        "dosage_text": "500 mg",
        "frequency_text": "Three times daily",
        "times_per_day": 3,
        "schedule_times": ["08:00", "14:00", "20:00"],
        **overrides,
    }
    resp = client.post("/api/v1/medications", json=payload, headers=auth(account["token"]))
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_order_with_schedules(client: TestClient):
    account = register(client)
    order = _create_order(client, account)
    assert order["status"] == "active"
    assert order["source"] == "manual"
    assert [s["time_of_day"][:5] for s in order["schedules"]] == ["08:00", "14:00", "20:00"]
    assert {s["label"] for s in order["schedules"]} == {"Morning", "Afternoon", "Evening"}


def test_frequency_without_times_creates_no_schedule_rows(client: TestClient):
    account = register(client)
    resp = client.post(
        "/api/v1/medications",
        json={"name": "Paracetamol", "times_per_day": 2, "frequency_text": "Twice daily"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 201
    assert resp.json()["schedules"] == []


def test_schedule_time_validation(client: TestClient):
    account = register(client)
    headers = auth(account["token"])
    for bad in (["25:00"], ["8am"], ["12:60"]):
        resp = client.post(
            "/api/v1/medications", json={"name": "X", "schedule_times": bad}, headers=headers
        )
        assert resp.status_code == 422, bad
    too_many = client.post(
        "/api/v1/medications",
        json={"name": "X", "schedule_times": ["01:00", "02:00", "03:00", "04:00", "05:00", "06:00", "07:00"]},
        headers=headers,
    )
    assert too_many.status_code == 422


def test_order_isolation(client: TestClient):
    patient = register(client)
    other = register(client)
    caregiver = register(client, role="caregiver")
    order = _create_order(client, patient)

    # another patient cannot read it, and their list is empty
    assert client.get(f"/api/v1/medications/{order['id']}", headers=auth(other["token"])).status_code == 404
    assert client.get("/api/v1/medications", headers=auth(other["token"])).json()["total"] == 0

    # a caregiver without consent sees nothing
    assert client.get(f"/api/v1/medications/{order['id']}", headers=auth(caregiver["token"])).status_code == 404

    # after consent, the caregiver can read (and the access is audited)
    grant_consent(client, patient, caregiver, scopes=["medications"])
    seen = client.get(f"/api/v1/medications/{order['id']}", headers=auth(caregiver["token"]))
    assert seen.status_code == 200
    listed = client.get("/api/v1/medications", headers=auth(caregiver["token"]))
    assert listed.json()["total"] == 1


def test_patch_is_audited(client: TestClient, db):
    from sqlalchemy import select

    from app.models import AuditLog

    account = register(client)
    order = _create_order(client, account)
    resp = client.patch(
        f"/api/v1/medications/{order['id']}",
        json={"dosage_text": "250 mg"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["dosage_text"] == "250 mg"
    entry = db.execute(
        select(AuditLog).where(AuditLog.action == "medication.correct")
    ).scalar_one_or_none()
    assert entry is not None
    assert entry.before["dosage_text"] == "500 mg"
    assert entry.after["dosage_text"] == "250 mg"


def test_stop_requires_reason_and_is_final(client: TestClient):
    account = register(client)
    order = _create_order(client, account)
    headers = auth(account["token"])

    assert client.post(f"/api/v1/medications/{order['id']}/stop", json={}, headers=headers).status_code == 422

    stopped = client.post(
        f"/api/v1/medications/{order['id']}/stop", json={"reason": "Course finished"}, headers=headers
    )
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
    assert stopped.json()["stop_reason"] == "Course finished"

    again = client.post(
        f"/api/v1/medications/{order['id']}/stop", json={"reason": "Again"}, headers=headers
    )
    assert again.status_code == 409


def test_log_upsert_same_slot(client: TestClient, db):
    from sqlalchemy import func, select

    from app.models import MedicationLog

    account = register(client)
    order = _create_order(client, account)
    slot = "2026-01-10T08:00:00+00:00"
    headers = auth(account["token"])

    first = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": slot, "status": "taken"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "taken"
    assert first.json()["taken_at"] is not None

    second = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": slot, "status": "skipped", "note": "Felt nauseous"},
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["status"] == "skipped"
    assert second.json()["taken_at"] is None

    count = db.execute(select(func.count()).select_from(MedicationLog)).scalar_one()
    assert count == 1


def test_day_view_and_date_bounds(client: TestClient):
    from datetime import date

    account = register(client)
    today = date.today()
    order = _create_order(
        client,
        account,
        start_date=today.isoformat(),
        end_date=today.isoformat(),
        schedule_times=["08:00"],
    )
    slot_iso = f"{today.isoformat()}T08:00:00+00:00"
    client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": slot_iso, "status": "taken"},
        headers=auth(account["token"]),
    )

    view = client.get(f"/api/v1/medications/schedule?date={today.isoformat()}", headers=auth(account["token"]))
    assert view.status_code == 200
    slots = view.json()
    assert len(slots) == 1
    assert slots[0]["slot_time"] == "08:00"
    assert slots[0]["log"]["status"] == "taken"

    tomorrow = (today + timedelta(days=1)).isoformat()
    assert client.get(f"/api/v1/medications/schedule?date={tomorrow}", headers=auth(account["token"])).json() == []


def test_adherence_math(client: TestClient):
    from datetime import date

    account = register(client)
    today = date.today()
    order = _create_order(
        client,
        account,
        start_date=(today - timedelta(days=2)).isoformat(),
        end_date=None,
        schedule_times=["00:00"],
    )
    headers = auth(account["token"])

    def log(day_offset: int, status: str) -> None:
        day = today - timedelta(days=day_offset)
        resp = client.post(
            f"/api/v1/medications/{order['id']}/logs",
            json={"scheduled_for": f"{day.isoformat()}T00:00:00+00:00", "status": status},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text

    log(2, "taken")
    log(1, "skipped")
    # today intentionally unlogged

    result = client.get("/api/v1/medications/adherence?days=3", headers=headers).json()
    assert result["expected"] == 3
    assert result["taken"] == 1
    assert result["skipped"] == 1
    assert result["unlogged"] == 1
    assert result["rate"] == round(1 / 3, 4)
    assert [d["expected"] for d in result["by_day"]] == [1, 1, 1]

    # a range that starts after start_date still counts every due slot
    short = client.get("/api/v1/medications/adherence?days=1", headers=headers).json()
    assert short["expected"] == 1


def test_adherence_respects_end_date(client: TestClient):
    from datetime import date

    account = register(client)
    today = date.today()
    _create_order(
        client,
        account,
        start_date=(today - timedelta(days=5)).isoformat(),
        end_date=(today - timedelta(days=1)).isoformat(),
        schedule_times=["00:00"],
    )
    result = client.get("/api/v1/medications/adherence?days=3", headers=auth(account["token"])).json()
    # two of the last 3 days fall inside [start, end]
    assert result["expected"] == 2


def test_caregiver_without_record_scope_cannot_log(client: TestClient):
    patient = register(client)
    caregiver = register(client, role="caregiver")
    order = _create_order(client, patient)
    grant_consent(client, patient, caregiver, scopes=["discharges"])  # no medications scope

    resp = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": "2026-01-10T08:00:00+00:00", "status": "taken"},
        headers=auth(caregiver["token"]),
    )
    assert resp.status_code == 404


def test_missed_dose_reason_history_and_correction(client: TestClient, db):
    from sqlalchemy import select

    from app.models import AuditLog

    account = register(client)
    order = _create_order(client, account)
    headers = auth(account["token"])
    slot = "2026-01-11T08:00:00+00:00"

    # a reason is only allowed for skipped/missed doses
    invalid = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": slot, "status": "taken", "reason": "forgot"},
        headers=headers,
    )
    assert invalid.status_code == 422

    skipped = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": slot, "status": "skipped", "reason": "forgot", "note": "Busy morning"},
        headers=headers,
    )
    assert skipped.status_code == 200, skipped.text
    assert skipped.json()["reason"] == "forgot"
    log_id = skipped.json()["id"]

    history = client.get("/api/v1/medications/history", headers=headers).json()
    assert history["total"] == 1
    item = history["items"][0]
    assert item["medicine_name"] == "Amoxicillin"
    assert item["reason"] == "forgot"
    assert item["status"] == "skipped"

    # correct the accidental entry: it was actually taken
    corrected = client.patch(
        f"/api/v1/medications/logs/{log_id}",
        json={"status": "taken", "note": "Corrected - I did take it"},
        headers=headers,
    )
    assert corrected.status_code == 200
    assert corrected.json()["status"] == "taken"
    assert corrected.json()["taken_at"] is not None
    assert corrected.json()["reason"] is None  # cleared for a taken dose

    audit = db.execute(
        select(AuditLog).where(AuditLog.action == "medication.log_correct")
    ).scalar_one()
    assert audit.before["status"] == "skipped"
    assert audit.after["status"] == "taken"


def test_log_correction_authorization(client: TestClient, db):
    patient = register(client)
    other = register(client)
    order = _create_order(client, patient)
    log = client.post(
        f"/api/v1/medications/{order['id']}/logs",
        json={"scheduled_for": "2026-01-12T08:00:00+00:00", "status": "skipped"},
        headers=auth(patient["token"]),
    ).json()

    assert (
        client.patch(
            f"/api/v1/medications/logs/{log['id']}", json={"status": "taken"}, headers=auth(other["token"])
        ).status_code
        == 404
    )

    from tests.helpers import create_hospital, make_professional

    professional = make_professional(client, db)
    # a professional who cannot access the patient gets 404 (existence hidden)
    assert (
        client.patch(
            f"/api/v1/medications/logs/{log['id']}", json={"status": "taken"}, headers=auth(professional["token"])
        ).status_code
        == 404
    )

    # a professional who *can* access the patient still may not correct patient logs
    hospital = create_hospital(db, "Square")
    scoped = make_professional(client, db, hospital_id=hospital)
    import uuid as _uuid

    from app.models import DischargeRecord

    record = DischargeRecord(
        patient_user_id=_uuid.UUID(patient["user"]["id"]),
        hospital_id=hospital,
        title="Scoped record",
        created_by=_uuid.UUID(patient["user"]["id"]),
    )
    db.add(record)
    db.commit()
    denied = client.patch(
        f"/api/v1/medications/logs/{log['id']}", json={"status": "taken"}, headers=auth(scoped["token"])
    )
    assert denied.status_code == 403
