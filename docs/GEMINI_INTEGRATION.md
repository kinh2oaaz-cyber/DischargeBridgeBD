# Gemini Integration

**Provider:** Google Gemini via the official `google-genai` SDK (server-side only).
**Code:** `backend/app/services/gemini.py` · **Prompt:** `backend/app/prompts/scanner_v1.txt`

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | *(empty)* | API key from https://ai.google.dev . Empty disables scanning (503 with a clear message; uploaded pages are kept). |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Multimodal model name. Check the current model list before changing it. |
| `GEMINI_TIMEOUT_SECONDS` | `120` | Request budget. |

The key lives only in the backend environment (Render → Environment). It is never exposed to the browser: the frontend only calls our own `/api/v1/scanner/scan`.

## Request flow

```
patient browser (camera/file pages)
   -> POST /api/v1/scanner/scan  (multipart, authenticated)
      -> validate each page (magic bytes, Pillow decode, size limit)
      -> store privately (outside the web root)
      -> google-genai generate_content (inline PDF/JPEG/PNG parts + prompt)
      -> strict Pydantic validation (ScanResult)
      -> persist a new extraction version (needs_review = true)
      -> patient reviews and confirms through the existing flow
```

## Supported input

- PDF, JPEG and PNG, up to 10 MB per page and 10 pages per scan (the same validation as the existing document upload). HEIC/HEIF/WebP phone photos are converted to JPEG server-side before storage.
- Bangla, English and mixed documents (the model is instructed to keep the original text).

## Structured output

The model must return one JSON object matching `backend/app/schemas/scanner.py`. Anything that fails validation is rejected (`502`) - it is never stored as a medical instruction.

## Failure handling

| Failure | Behaviour |
|---|---|
| Key missing | `503`, pages saved, documents marked `needs_manual` |
| Timeout / rate limit / upstream error | `503`, documents marked `failed`, retry keeps the pages |
| Invalid or empty model output | `502`, nothing is persisted as instructions |

## Data handling

Document pages are transmitted to Google's API for processing. Retention depends on Google's current API terms and plan - **review https://ai.google.dev/gemini-api/docs before processing real patient documents**. This project sends no application records, only the uploaded pages and the prompt. Document contents are never logged.
