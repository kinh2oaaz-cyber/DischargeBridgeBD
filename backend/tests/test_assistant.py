"""DxGPT patient assistant tests (Stage 1, Feature 4). Provider always mocked."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import dxgpt
from seed_content import seed_warning_rules
from tests.helpers import auth, register

CAPTURED: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _provider_configured(monkeypatch):
    """Tests must never depend on a real provider key being present."""
    monkeypatch.setattr(dxgpt, "is_configured", lambda: True)


def _fake_ask(answer: str = "Take your medicine after food.", sources=None):
    async def run(description: str, *, lang: str = "en", timezone: str = "Asia/Dhaka", timeout=None):
        CAPTURED["description"] = description
        return {
            "answer": answer,
            "sources": sources or [{"title": "WHO", "url": "https://www.who.int"}],
            "detected_lang": lang,
            "provider": "DxGPT (Fundación 29)",
        }

    return run


def _conversation(client: TestClient, account: dict) -> dict:
    resp = client.post(
        "/api/v1/assistant/conversations", json={"locale": "en"}, headers=auth(account["token"])
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_conversation_crud_and_isolation(client: TestClient):
    owner = register(client)
    other = register(client)
    conversation = _conversation(client, owner)
    owner_headers = auth(owner["token"])

    listed = client.get("/api/v1/assistant/conversations", headers=owner_headers).json()
    assert [item["id"] for item in listed] == [conversation["id"]]

    # another user can neither read nor write it
    assert (
        client.get(f"/api/v1/assistant/conversations/{conversation['id']}", headers=auth(other["token"])).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/assistant/conversations/{conversation['id']}/messages",
            json={"content": "hello"},
            headers=auth(other["token"]),
        ).status_code
        == 404
    )

    assert client.delete(f"/api/v1/assistant/conversations/{conversation['id']}", headers=owner_headers).status_code == 200
    assert (
        client.get(f"/api/v1/assistant/conversations/{conversation['id']}", headers=owner_headers).status_code
        == 404
    )


def test_message_with_mocked_provider(client: TestClient, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_ask", _fake_ask())
    account = register(client)
    conversation = _conversation(client, account)

    resp = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        json={"content": "When should I take my medicine?"},
        headers=auth(account["token"]),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == "Take your medicine after food."
    assert body["assistant_message"]["provider"] == "DxGPT (Fundación 29)"
    # provenance label first, then the real provider citations
    assert body["assistant_message"]["sources"][0]["kind"] == "general_information"
    assert body["assistant_message"]["sources"][1]["url"] == "https://www.who.int"
    assert "verify_with_professional" in body["assistant_message"]["safety_flags"]
    assert body["provider_available"] is True

    detail = client.get(
        f"/api/v1/assistant/conversations/{conversation['id']}", headers=auth(account["token"])
    ).json()
    assert len(detail["messages"]) == 2
    # the conversation title is taken from the first question
    assert detail["conversation"]["title"].startswith("When should")


def test_unsafe_answer_is_replaced(client: TestClient, monkeypatch):
    for unsafe in (
        "You should stop taking your medicine now.",
        "Double your dose tonight.",
        "You are safe, no need to see a doctor.",
    ):
        monkeypatch.setattr(dxgpt, "run_ask", _fake_ask(answer=unsafe))
        account = register(client)
        conversation = _conversation(client, account)
        body = client.post(
            f"/api/v1/assistant/conversations/{conversation['id']}/messages",
            json={"content": "What should I do?"},
            headers=auth(account["token"]),
        ).json()
        message = body["assistant_message"]
        assert message["status"] == "fallback", unsafe
        assert message["safety_flags"], unsafe
        assert "can't safely answer" in message["content"]
        assert unsafe not in message["content"]


def test_emergency_short_circuits_the_ai(client: TestClient, db, monkeypatch):
    seed_warning_rules(db)

    async def must_not_run(*args, **kwargs):
        raise AssertionError("DxGPT must not be called for an emergency")

    monkeypatch.setattr(dxgpt, "run_ask", must_not_run)

    account = register(client)
    conversation = _conversation(client, account)
    body = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        json={"content": "I have chest pain and cannot breathe"},
        headers=auth(account["token"]),
    ).json()

    assert body["warning"]["emergency"] is True
    assert body["assistant_message"]["status"] == "emergency"
    assert body["assistant_message"]["provider"] == "deterministic-warning-engine"
    assert "999" in body["assistant_message"]["content"]

    from sqlalchemy import select

    from app.models import WarningEvent

    event = db.execute(select(WarningEvent)).scalars().first()
    assert event is not None
    assert event.level == "emergency"


def test_provider_not_configured_fallback(client: TestClient, monkeypatch):
    monkeypatch.setattr(dxgpt, "is_configured", lambda: False)
    account = register(client)
    conversation = _conversation(client, account)
    body = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        json={"content": "What is hypertension?"},
        headers=auth(account["token"]),
    ).json()
    assert body["provider_available"] is False
    assert body["assistant_message"]["status"] == "fallback"
    assert "not available" in body["assistant_message"]["content"]


def test_provider_unavailable_fallback(client: TestClient, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise dxgpt.DxGPTUnavailable("timed out")

    monkeypatch.setattr(dxgpt, "run_ask", unavailable)
    account = register(client)
    conversation = _conversation(client, account)
    body = client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        json={"content": "Explain my discharge summary"},
        headers=auth(account["token"]),
    ).json()
    assert body["provider_available"] is False
    assert body["assistant_message"]["status"] == "fallback"


def test_context_is_minimised_to_own_patient(client: TestClient, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_ask", _fake_ask())
    mine = register(client)
    stranger = register(client)
    headers = auth(mine["token"])

    client.post("/api/v1/medications", json={"name": "MyOwnMedicine"}, headers=headers)
    client.post(
        "/api/v1/medications", json={"name": "SecretMedicine"}, headers=auth(stranger["token"])
    )
    conversation = _conversation(client, mine)
    client.post(
        f"/api/v1/assistant/conversations/{conversation['id']}/messages",
        json={"content": "Which medicines am I taking?"},
        headers=headers,
    )
    description = CAPTURED["description"]
    assert "MyOwnMedicine" in description
    assert "SecretMedicine" not in description
    assert stranger["user"]["id"] not in description

    detail = client.get(f"/api/v1/assistant/conversations/{conversation['id']}", headers=headers).json()
    assistant_message = next(m for m in detail["messages"] if m["role"] == "assistant")
    # grounded label appears because patient context was actually sent
    assert assistant_message["sources"][0]["kind"] == "patient_record"


def test_rate_limit(client: TestClient, monkeypatch):
    monkeypatch.setattr(dxgpt, "run_ask", _fake_ask())
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_MINUTE", 1)
    account = register(client)
    conversation = _conversation(client, account)
    url = f"/api/v1/assistant/conversations/{conversation['id']}/messages"
    assert client.post(url, json={"content": "one"}, headers=auth(account["token"])).status_code == 200
    assert client.post(url, json={"content": "two"}, headers=auth(account["token"])).status_code == 429


def test_bangla_conversation(client: TestClient, monkeypatch):
    async def bangla(description: str, *, lang: str = "en", timezone: str = "Asia/Dhaka", timeout=None):
        assert lang == "bn"
        return {
            "answer": "আপনার ওষুধ খাবারের পরে নিন।",
            "sources": [],
            "detected_lang": "bn",
            "provider": "DxGPT (Fundación 29)",
        }

    monkeypatch.setattr(dxgpt, "run_ask", bangla)
    account = register(client)
    resp = client.post(
        "/api/v1/assistant/conversations", json={"locale": "bn"}, headers=auth(account["token"])
    ).json()
    body = client.post(
        f"/api/v1/assistant/conversations/{resp['id']}/messages",
        json={"content": "আমার ওষুধ কখন খেতে হবে?"},
        headers=auth(account["token"]),
    ).json()
    assert body["assistant_message"]["content"] == "আপনার ওষুধ খাবারের পরে নিন।"
