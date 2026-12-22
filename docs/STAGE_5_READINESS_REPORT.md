# Stage 5 Readiness Report

**Date:** 2026-12-22 · **Project:** DischargeBridge BD · **Database:** Supabase PostgreSQL 17.12
**Repository:** https://github.com/kinh2oaaz-cyber/DischargeBridgeBD

## 1. Method

The current checkout was audited and executed rather than trusted from earlier reports. Baseline runs were repeated on this machine and in GitHub Actions, with the result treated as authoritative only when a full run completed cleanly.

## 2. What was inspected

Backend models, migrations, routers, services and tests; the frontend routing, pages, components, i18n namespaces and PWA files; the DxGPT client and prompt files; Supabase configuration (roles, RLS, pooler); the CI workflows; and the deployment configuration.

## 3. What was already working (verified, not assumed)

Authentication and rotating refresh sessions, RBAC with caregiver consent and hospital scoping, discharge interpretation with a deterministic fallback, medication schedule/logs/reasons/corrections, recovery check-ins, wound observations, personalised insights, the unified Today experience, the recovery timeline, bilingual summary PDFs, the DxGPT assistant and clinician differential diagnosis, the emergency QR card, clinical review governance, English/Bangla parity and the PWA shell.

## 4. Issues found and fixed

| Severity | Issue | Fix |
|---|---|---|
| High (latent crash) | `HTTPException` used but not imported in the medication-correction endpoint - a same-hospital professional would have hit a `NameError` (500) instead of 403 | Imported, and the branch is now covered by a test |
| High | `/tasks/assigned` did not re-check caregiver consent, so a revoked caregiver still saw assigned tasks | Consent is checked live; a regression test and the caregiver E2E cover it |
| Medium | Six frontend files contained double-encoded UTF-8 (`â€¦` instead of `…`) from an earlier PowerShell rewrite | Repaired line by line and re-verified |
| Medium | Assistant tests passed only because the local `.env` had a DxGPT key; CI (no `.env`) failed 4 tests | Tests now clear the key and patch `is_configured` explicitly |
| Medium | A timeline test depended on the wall clock (an 08:00 slot is not "due" before 08:00 UTC) | Uses 00:00 |
| Low | Ambiguous accessible names (mic button vs. text field; duplicate sentence on the revoked QR page) | Renamed and de-duplicated |
| Low | Two simultaneous pytest runs deadlocked on the shared local test database | Both killed; a single run is used |

## 5. Open findings

**Critical:** none. **High:** none.

**Medium**
- No multi-factor authentication.
- Rate limiting is in-process (single instance only).
- No automated dependency-vulnerability scanning in CI.
- Remote Supabase latency (2-4 s per API call from this location) makes the UI feel slow.

**Low**
- Access tokens stay valid up to 30 minutes after a password change (refresh sessions are revoked immediately).
- Uploaded documents rely on OS/disk protection, not application-level encryption.
- Duplicate API calls in React StrictMode during development.

## 6. Real-world validation

See [REAL_WORLD_TEST_SCENARIOS.md](REAL_WORLD_TEST_SCENARIOS.md) - scenarios A-F mapped to the actual automated tests, including what could **not** be verified (real OCR quality on physical papers, Bangla speech on devices, live DxGPT answer quality, comprehension testing with real patients).

## 7. Security and privacy

See [SECURITY_AND_PRIVACY_REVIEW.md](SECURITY_AND_PRIVACY_REVIEW.md). No critical or high findings. Supabase RLS is enabled on every public table with no policies, and anon REST reads were verified to return no rows.

## 8. Reliability and performance

- Backend queries are paginated and indexed by patient + time; the timeline aggregates at read time.
- Duplicate submissions are prevented (unique log slot, validated task transitions).
- The service worker caches only static assets - no patient API responses.
- Errors are handled centrally and logged without patient content.
- Bundle: the analytics page (Recharts) is the largest lazy chunk (~450 kB); the initial bundle is ~365 kB.

## 9. Deployment readiness

- **GitHub:** code pushed to `main`; CI runs on every push/PR. The Pages workflow is manual (the GitHub Pages deployment remains live as an alternative).
- **Frontend target:** Vercel (`frontend/vercel.json`) - pending the owner connecting the Vercel account. The live GitHub Pages site is https://kinh2oaaz-cyber.github.io/DischargeBridgeBD/ (verified 200, manifest served, SPA deep links).
- **Backend:** the frontend host serves static files only. A Python host with a public HTTPS URL is required, and `VITE_API_ORIGIN` must point to it. Until then the deployed site loads but API calls fail.
- **Database:** Supabase, unchanged and migrated.

## 10. Test results (this checkout)

```
Backend pytest    220 passed   (also verified in GitHub Actions)
Frontend vitest    12 passed
Playwright E2E      4 passed  (patient, caregiver, emergency QR, Stage 4)
TypeScript         clean
Production build   success
Ruff               clean
```

GitHub Actions run `51008372753`: **success** (backend + frontend jobs). GitHub Pages deployment `51008851279`: **success**.

## 11. Final readiness decision

| Question | Answer |
|---|---|
| Deployment ready? | **Yes** for the frontend (Vercel config ready; GitHub Pages currently live); the backend still needs a host. |
| Controlled pilot ready? | **No** - warning rules and guides await clinician sign-off; no privacy/clinical governance review has been completed. |
| Real-patient use ready? | **No** - no clinical validation or regulatory assessment exists. |
| Clinical review complete? | **No** - content remains `in_review` unless a verified professional approves it via the review endpoints. |

A successful public deployment does not make this clinically validated. The remaining blockers are clinical sign-off, a formal privacy/security assessment, and pilot governance - not software features.
