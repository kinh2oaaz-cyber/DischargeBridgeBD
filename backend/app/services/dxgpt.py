"""DxGPT clinical AI client (Fundación 29), professionals and patients.

Two documented operations are used:
- ``POST /api/diagnose`` - differential diagnosis (professionals only),
- ``POST /api/ask`` - medical question answering (the patient assistant).

Transport: the gateway answers ``{"result":"processing"}`` and pushes the
result over Azure Web PubSub to the ``myuuid`` sent with the request, so each
call negotiates a short-lived token, opens the socket, submits and waits.

Nothing here logs clinical text or returned answers.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from time import monotonic

import httpx
import websockets

from app.core.config import settings


class DxGPTError(Exception):
    """DxGPT rejected the request or returned an error."""


class DxGPTUnavailable(DxGPTError):
    """DxGPT could not be reached or did not answer in time."""


def is_configured() -> bool:
    return bool(settings.DXGPT_API_KEY.strip())


def _headers() -> dict[str, str]:
    return {"Ocp-Apim-Subscription-Key": settings.DXGPT_API_KEY.strip()}


def _base() -> str:
    return settings.DXGPT_API_BASE_URL.rstrip("/")


async def _run(endpoint: str, body: dict, *, timeout: float | None = None) -> dict:
    """Submit to `/api/<endpoint>` and return the pushed result payload."""
    if not is_configured():
        raise DxGPTUnavailable("DxGPT is not configured on this server")

    budget = timeout or settings.DXGPT_TIMEOUT_SECONDS
    myuuid = str(uuid.uuid4())
    payload = {**body, "myuuid": myuuid}

    try:
        async with httpx.AsyncClient(timeout=budget) as client:
            negotiate = await client.post(
                f"{_base()}/api/pubsub/negotiate", json={"myuuid": myuuid}, headers=_headers()
            )
            if negotiate.status_code in (401, 403):
                raise DxGPTError("DxGPT rejected the subscription key")
            if negotiate.status_code >= 500:
                raise DxGPTUnavailable("DxGPT is unavailable right now")
            if negotiate.status_code != 200:
                raise DxGPTError(f"DxGPT negotiate failed ({negotiate.status_code})")
            info = negotiate.json()

            async with websockets.connect(
                info["url"], subprotocols=["json.webpubsub.azure.v1"], open_timeout=15
            ) as socket:
                submitted = await client.post(
                    f"{_base()}/api/{endpoint}", json=payload, headers=_headers()
                )
                if submitted.status_code == 429:
                    raise DxGPTUnavailable("The DxGPT quota is exhausted right now")
                if submitted.status_code in (401, 403):
                    raise DxGPTError("DxGPT rejected the subscription key")
                if submitted.status_code >= 400:
                    raise DxGPTError(f"DxGPT rejected the request ({submitted.status_code})")

                deadline = monotonic() + budget
                while monotonic() < deadline:
                    raw = await asyncio.wait_for(socket.recv(), timeout=max(1.0, deadline - monotonic()))
                    message = json.loads(raw)
                    if message.get("type") != "message":
                        continue  # system / progress envelopes
                    data = message.get("data") or {}
                    if data.get("type") == "error":
                        raise DxGPTError("DxGPT could not process this request")
                    if data.get("type") == "result":
                        result = data.get("data") or {}
                        if result.get("result") != "success":
                            raise DxGPTError("DxGPT did not return a result")
                        return result
                raise DxGPTUnavailable("DxGPT did not answer in time")
    except asyncio.TimeoutError as exc:
        raise DxGPTUnavailable("DxGPT did not answer in time") from exc
    except (httpx.HTTPError, OSError) as exc:
        raise DxGPTUnavailable("Could not reach DxGPT") from exc
    except websockets.exceptions.WebSocketException as exc:
        raise DxGPTUnavailable("Could not reach DxGPT") from exc


async def run_differential(
    description: str,
    *,
    timezone: str = "Asia/Dhaka",
    timeout: float | None = None,
) -> dict:
    """Differential diagnosis for a clinical description (professionals)."""
    payload = await _run(
        "diagnose", {"description": description, "timezone": timezone}, timeout=timeout
    )
    return {
        "suggestions": payload.get("data") or [],
        "provider": "DxGPT (Fundación 29)",
        "detected_lang": payload.get("detectedLang"),
    }


def _collect_sources(node, found: list[dict], depth: int = 0) -> None:
    """Pull {title,url} pairs out of the citation payload without inventing any."""
    if depth > 6 or len(found) >= 8:
        return
    if isinstance(node, dict):
        url = node.get("url") or node.get("link") or node.get("source_url")
        title = node.get("title") or node.get("citation") or node.get("name")
        if isinstance(url, str) and url.startswith("http") and all(item["url"] != url for item in found):
            found.append({"title": title or url, "url": url})
        for value in node.values():
            _collect_sources(value, found, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _collect_sources(value, found, depth + 1)


async def run_ask(
    description: str,
    *,
    lang: str = "en",
    timezone: str = "Asia/Dhaka",
    timeout: float | None = None,
) -> dict:
    """Medical question answering (the patient assistant)."""
    payload = await _run(
        "ask",
        {"description": description, "lang": lang, "timezone": timezone},
        timeout=timeout,
    )
    sources: list[dict] = []
    _collect_sources(payload.get("sonarData"), sources)
    return {
        "answer": (payload.get("medicalAnswer") or "").strip(),
        "sources": sources,
        "detected_lang": payload.get("detectedLang"),
        "provider": "DxGPT (Fundación 29)",
    }
