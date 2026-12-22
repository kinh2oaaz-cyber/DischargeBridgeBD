"""Google Gemini document-understanding client (server-side only).

Uses the official google-genai SDK with multimodal parts (PDF/images).
The API key never leaves the backend, and document contents are never logged.
"""

from __future__ import annotations

from app.core.config import settings


class GeminiError(Exception):
    """Gemini rejected the request or returned unusable output."""


class GeminiUnavailable(GeminiError):
    """Temporary failure: timeout, rate limit or upstream error."""


class GeminiNotConfigured(GeminiError):
    """No API key is configured on this server."""


def is_configured() -> bool:
    return settings.gemini_configured


def _client():
    from google import genai

    return genai.Client(api_key=settings.GEMINI_API_KEY.strip())


def _classify(exc: Exception) -> GeminiError:
    """Map an SDK/transport error onto our error taxonomy."""
    message = str(exc).lower()
    if "429" in message or "rate" in message or "quota" in message or "timeout" in message or "unavailable" in message or "503" in message:
        return GeminiUnavailable("The document reader is busy right now. Please try again.")
    if "401" in message or "403" in message or "api key" in message or "permission" in message:
        return GeminiError("The document reader is not authorised. Check the Gemini configuration.")
    if "404" in message or "not_found" in message or "not found" in message:
        return GeminiError("The configured Gemini model is not available. Check GEMINI_MODEL.")
    return GeminiError("The document reader could not process this document.")


def analyze_document(pages: list[tuple[bytes, str]], prompt: str) -> str:
    """Send document pages (bytes, mime type) plus a prompt; return raw text.

    Raises GeminiNotConfigured / GeminiUnavailable / GeminiError.
    """
    if not is_configured():
        raise GeminiNotConfigured("Gemini is not configured on this server")

    from google.genai import types

    contents: list = [
        types.Part.from_bytes(data=data, mime_type=mime) for data, mime in pages
    ]
    contents.append(prompt)

    try:
        client = _client()
        response = None
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=settings.GEMINI_MODEL,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        temperature=0,
                        response_mime_type="application/json",
                        max_output_tokens=settings.AI_MAX_OUTPUT_TOKENS * 3,
                    ),
                )
                break
            except Exception as exc:  # noqa: BLE001 - retry only transient failures
                classified = _classify(exc)
                last_error = classified
                if isinstance(classified, GeminiUnavailable) and attempt < 2:
                    import time

                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise classified from exc
        if response is None:
            raise last_error or GeminiUnavailable("The document reader is unavailable.")
    except GeminiError:
        raise

    text = getattr(response, "text", None)
    if not text or not text.strip():
        raise GeminiError("The document reader returned an empty answer.")
    return text


def model_name() -> str:
    return settings.GEMINI_MODEL
