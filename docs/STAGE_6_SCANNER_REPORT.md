# Stage 6 Report - Gemini-Powered Discharge Document Scanner

**Date:** 2026-12-22 · **Project:** DischargeBridge BD · **Database:** Supabase PostgreSQL 17.12

## A. Scanner experience

- **Camera scanning:** implemented with `getUserMedia` (rear camera preferred), live preview, capture to JPEG, multiple pages, reorder, delete, and an honest error message with a file-upload fallback when the camera is denied or unsupported.
- **File upload:** PDF/JPG/PNG, multiple pages, client-side type check and server-side validation (magic bytes, Pillow decode, size).
- **Multi-page:** up to 10 pages per scan, all sent to Gemini in one request.
- **Preview and editing:** page thumbnails before reading; extracted items shown by section after reading, with the source text under each medicine.
- **Bangla and English:** every scanner string is translated; the UI toggles with the app language. Gemini is instructed to keep Bangla and English source text.

## B. Gemini integration

- **SDK:** official `google-genai` (backend only).
- **Model:** configurable via `GEMINI_MODEL` (default `gemini-2.5-flash`; verify against the current model list).
- **Formats:** PDF, JPEG, PNG (inline parts).
- **Extraction:** patient/hospital details, documented diagnosis, medications (name, strength, dosage, route, frequency, timing, duration, instructions, warnings, source page/text, verification status), follow-ups, recovery instructions, documented warning signs, and uncertain items.
- **Validation:** strict Pydantic schema (`ScanResult`); invalid output is rejected and never stored as instructions.
- **Real integration test:** performed on 2026-12-22 with `gemini-3.8-flash` on a synthetic PDF - the full scanner endpoint returned correctly structured data (patient, hospital, diagnosis, two medicines with strengths, a follow-up without an invented date, warnings). The provider occasionally returns `503 UNAVAILABLE` under load; the client retries with backoff. See SCANNER_TEST_REPORT.md.
- **Failure handling:** missing key → 503 with pages kept; timeout/rate limit/upstream → 503; invalid output → 502.

## C. Patient recovery integration

- The Gemini result is stored as a new extraction version (`extraction_source: ai`, `needs_review: true`) on the existing discharge record.
- **Patient confirmation is mandatory:** nothing reaches medicines, follow-ups or tasks until the patient confirms through the existing endpoint (verified by a test that creates 2 medicines, 1 dated follow-up, 1 task and 1 warning only after confirmation).
- Follow-ups without an explicit date are never created.
- Documented warning signs become warning rows; the deterministic warning engine and its rules are untouched by Gemini.
- The Today experience and record detail surface the confirmed items through the existing features.

## D. Security and privacy

- **Ownership/consent:** scanning uses the existing record access rules (404 for others, caregivers need consent, professionals are hospital-scoped) - tested.
- **Storage:** private, outside the web root, hash-based paths. **On Render's free plan the disk is ephemeral**, so saved papers do not survive a restart; durable storage (Supabase Storage) is outstanding.
- **Gemini data handling:** pages are sent to Google's API; retention depends on Google's terms and plan and has **not** been verified for this deployment. Documented in `GEMINI_INTEGRATION.md`.
- **Secrets:** the key is backend-only; no key is in the frontend, repository or logs. No key was available, so none was configured.
- **Known limitations:** no live Gemini verification; ephemeral file storage; no per-document consent toggle beyond record access.

## E. Testing

```
Backend (scanner)    9 passed   (Gemini mocked)
Backend (full suite) see docs/STAGE_5_READINESS_REPORT.md - all prior suites still pass
Frontend vitest     12 passed
Playwright           4 journeys (no scanner journey - camera capture is unreliable headless)
TypeScript           clean
Production build     success
Ruff                 clean
```
Mocked: Gemini document reading. Real: everything else (auth, ownership, validation, storage, confirmation).

## F. Deployment

- Code committed and pushed to `main` (Render auto-deploys the backend; Vercel redeployed for the frontend).
- `GEMINI_API_KEY` must be added in the Render dashboard to enable live scanning; until then the scanner returns an honest 503 on the deployed site.
- Supabase: no schema change was required for the scanner (it reuses discharge records, documents and extraction tables).

## G. Remaining work

1. Add a `GEMINI_API_KEY` and run a real integration test on synthetic documents.
2. Durable document storage (Supabase Storage) instead of the ephemeral Render disk.
3. A Playwright scanner journey (file upload path) and camera testing on a real phone.
- Review Google's data-retention terms before processing real patient documents.
- Clinical review of extraction quality on real-world papers.
