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

**Performed on 2026-12-22** with a real key and `gemini-3.8-flash` (the model list showed the older default `gemini-2.5-flash` is no longer available to new users).

A synthetic English discharge PDF was scanned through the real `/api/v1/scanner/scan` endpoint:

```
scan status: 201        model: gemini-3.8-flash
document_type: Discharge Summary | language: English
hospital: Demo Hospital | patient: Rahim Uddin
diagnosis: Acute appendicitis, post appendectomy
medications: [('Tab. Ceftriaxone', '1 gm', 'twice daily', 'conflicting_information'),
              ('Tab. Paracetamol', '500 mg', '1+0+1', 'clear')]
follow_ups: [(None, 'surgical OPD', 'clear')]   # "after 7 days" was NOT turned into a date
instructions: 2 | warnings: 2 | uncertain: 1
```

Observations: medicine names and doses were preserved verbatim, the relative follow-up phrase was correctly left without a date, and one medicine was honestly marked as conflicting rather than trusted.

The provider returned intermittent `503 UNAVAILABLE` ("high demand") responses during testing; the client now retries transient failures with backoff. One run's worth of extraction quality is not a clinical evaluation.
