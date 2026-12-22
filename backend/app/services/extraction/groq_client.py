"""Groq chat-completions client (server-side only).

Never logs document text or model output. Distinguishes "provider
unavailable" (503) from "provider error" (502) so the API can respond
honestly instead of fabricating an extraction.
"""

from __future__ import annotations

import json
import time

import httpx

from app.core.config import settings


class AIProviderError(Exception):
    """The provider rejected the request (configuration/authorisation)."""


class AIProviderUnavailable(AIProviderError):
    """Temporary failure: timeout, rate limit or upstream 5xx."""


def is_configured() -> bool:
    return settings.ai_configured


def _post(payload: dict) -> httpx.Response:
    url = f"{settings.AI_API_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Content-Type": "application/json",
    }
    try:
        return httpx.post(
            url, json=payload, headers=headers, timeout=settings.AI_TIMEOUT_SECONDS
        )
    except httpx.TimeoutException as exc:
        raise AIProviderUnavailable("The AI service timed out") from exc
    except httpx.HTTPError as exc:
        raise AIProviderUnavailable("The AI service could not be reached") from exc


def _request_json(system_prompt: str, user_prompt: str) -> str:
    payload = {
        "model": settings.AI_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0,
        "max_tokens": settings.AI_MAX_OUTPUT_TOKENS,
        "response_format": {"type": "json_object"},
    }

    last_error: Exception | None = None
    for attempt in range(max(1, settings.AI_MAX_RETRIES + 1)):
        resp = _post(payload)
        if resp.status_code == 200:
            try:
                return resp.json()["choices"][0]["message"]["content"]
            except (KeyError, IndexError, ValueError) as exc:
                raise AIProviderError("The AI service returned an unexpected response") from exc
        if resp.status_code in (401, 403):
            raise AIProviderError("The AI service rejected the credentials")
        if resp.status_code in (400, 404):
            raise AIProviderError("The AI service rejected the request")
        # 429 / 5xx -> retry a little, then give up
        last_error = AIProviderUnavailable(
            "The AI service is busy or unavailable right now"
        )
        if attempt < settings.AI_MAX_RETRIES:
            time.sleep(min(2 ** attempt, 4) * 0.5)

    raise last_error or AIProviderUnavailable("The AI service is unavailable")


def complete_json(system_prompt: str, user_prompt: str) -> dict:
    """Call the model and parse a JSON object. Raises AIProviderError."""
    raw = _request_json(system_prompt, user_prompt)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AIProviderError("The AI service returned invalid JSON") from exc
    if not isinstance(parsed, dict):
        raise AIProviderError("The AI service returned an unexpected structure")
    return parsed


def model_name() -> str:
    return settings.AI_MODEL
