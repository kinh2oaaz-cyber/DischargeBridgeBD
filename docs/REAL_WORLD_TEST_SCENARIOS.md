# Real-World Test Scenarios

**Date:** 2026-12-22 · Synthetic data only; the DxGPT provider is mocked in automated tests.

Each scenario lists what was exercised, by which automated test, and what could not be verified.

## Scenario A - Patient returning home

| Step | Coverage |
|---|---|
| Registration and login | `test_auth.py` (17), Playwright `patient.spec.ts` |
| Upload a discharge document | `test_documents.py` (PDF text layer, PNG, spoofed types, size limit, download auth) |
| Extract information | `test_extraction.py` (fallback extractor on a realistic discharge text) |
| Identify unclear/missing instructions | `test_extraction.py` (missing fields, relative dates dropped and flagged, injection flagged) |
| Review and correct | `test_extraction.py` (manual correction creates a new version, history kept) |
| Confirm into the plan | `test_extraction.py` (idempotent confirm), `test_journey.py` |
| Today's tasks | `test_today.py` (4) |
| Medication schedule | `test_medications.py` (13) |
| Recovery check-in | `test_recovery.py` (14) |
| Understand warnings | `test_warnings.py`, warning explanations shown in the UI |
| Recovery progress | `test_timeline.py` (7), `test_insights.py` (5) |

Not verified: real OCR quality on photographed or handwritten Bangla papers (needs a physical document set), and clinician assessment of extraction quality.

## Scenario B - Family caregiver

`test_consents.py`, `test_shared_care.py`, Playwright `caregiver.spec.ts`.

Verified: invitation, consent acceptance, scoped data access, task assignment/accept/completion, revocation blocking access immediately (404), assigned-task list emptied after revocation, patient records preserved.

Not verified: a caregiver using the UI to send an invitation (the E2E sets consent up through the API; the UI flow is covered by the consent API tests).

## Scenario C - Medication adherence

`test_medications.py` covers scheduled/pending/overdue slots, taken logging, skipped with reason, correction with before/after audit, history, duplicate-slot upsert (one row, not two), and UTC slot semantics. A missed dose never generates a "take an extra dose" hint - the app has no such logic and the UI says so.

## Scenario D - Warning and emergency experience

- `test_warnings.py`: deterministic matching, severity, emergency flag, exact disclaimer, admin-only unapproved rules, rule review requiring a clinician.
- `test_emergency_card.py`: token resolution, revoke/regenerate, field selection, access log, 404 for invalid tokens.
- `test_recovery.py`: a check-in that matches an emergency rule creates a warning event and notifies a consented caregiver.
- `test_assistant.py`: an emergency message short-circuits the AI (a fake provider that would fail the test if called).
- Emergency guidance is served without AI (`/emergency-guidance`, tested).
- Rate limiting is tested; an expired session returns 401.

Not verified: live behaviour on a real phone in a real emergency.

## Scenario E - AI assistant

`test_assistant.py` (provider mocked) covers: answers with provider metadata, provenance labels, unsafe-answer replacement (stop medicine / double dose / false reassurance), emergency short-circuit, provider unavailable, missing configuration, Bangla locale, context minimisation (another patient's data never enters), conversation privacy and rate limiting.

`test_extraction.py` covers malformed AI output (retry then fallback), provider unavailable (503, nothing stored), and prompt injection in documents.

`test_clinical.py` covers professional-only differential diagnosis, hospital scoping, 503/502 and validation.

Not verified: the actual quality of DxGPT's answers (only one live call was made during integration), and behaviour under a real provider timeout.

## Scenario F - Reliability and low connectivity

- Network failure in the frontend shows the server error text and a retry; the API client refreshes the session once on 401.
- Duplicate submissions: the medication log upsert is unique per (order, slot); task actions are validated by status transitions.
- The service worker caches only static assets - API responses are explicitly excluded, so no patient data is stored offline.
- Not verified: throttled-network testing on real devices, browser refresh during a request.

## Bangla-first usability

- All UI strings exist in English and Bangla (the parity test fails the build if one is missing).
- The UI defaults to Bangla when the browser language is Bengali.
- Verified live in the browser (Recovery page rendered in Bangla).
- Not verified: comprehension testing with real patients or elderly users - this needs human participants.

## Accessibility

Implemented: labelled controls, 44px touch targets, visible focus rings, `aria-pressed`/`aria-live` states, skip links, text alternatives for voice features. Automated screen-reader or WCAG certification was **not** performed.
