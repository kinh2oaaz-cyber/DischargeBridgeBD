# Scanner Test Report

**Date:** 2026-12-22 · Gemini is **mocked** in every automated test (no live key in this environment).

## Backend - `backend/tests/test_scanner.py` (9 tests)

| Test | Verifies |
|---|---|
| `test_multi_page_scan` | 3 pages accepted, extraction version 1 stored, source spans kept, relative follow-up date dropped and flagged, unclear medication surfaced as ambiguous, `needs_review` true |
| `test_confirmed_scan_flows_into_the_plan` | After the patient confirms: 2 medicines, 1 follow-up (only the dated one), 1 task, 1 warning |
| `test_not_configured_keeps_the_pages` | 503 without a key, pages saved with `needs_manual` |
| `test_invalid_model_output_is_rejected` | Non-JSON and wrong-shape output → 502, nothing stored as instructions |
| `test_provider_unavailable` | Provider failure → 503 |
| `test_upload_validation` | Text file rejected, spoofed PNG (real PDF) rejected, no files → 422 |
| `test_cannot_scan_into_another_patients_record` | 404 for another patient's record |
| `test_caregiver_with_consent_can_scan` | 404 without consent, 201 with it |
| `test_professional_can_scan_for_their_hospital` | Hospital-scoped professional can scan |

## Frontend

- TypeScript compiles cleanly; the production build succeeds.
- Translation parity test: all scanner strings exist in English and Bangla.
- The scanner page was not covered by a Playwright journey (camera capture in headless Chromium is unreliable); the full flow through the API is covered by the backend tests above.

## Real Gemini integration test

**Not performed** - no `GEMINI_API_KEY` is configured. Once a key is available:

```powershell
$env:GEMINI_API_KEY = "<key>"
# then scan a synthetic discharge PDF through the app and compare the extracted fields
```

Do not treat the mocked tests as proof of the model's extraction quality.
