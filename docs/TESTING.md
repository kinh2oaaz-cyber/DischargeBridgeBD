# Testing

## Automated suites

```powershell
# Backend - pytest against a real PostgreSQL database
cd backend
$env:PYTHONPATH=''          # only on machines with a global PYTHONPATH
uv run python -m pytest -q

# Frontend - vitest + type-check + production build
cd frontend
npm test
npm run build
```

| Suite | Location | Covers |
|---|---|---|
| Auth | `backend/tests/test_auth.py` | register/login/refresh/logout, password reset, rate limits, headers |
| Accounts & consent | `test_accounts.py`, `test_consents.py` | profiles, preferences, consent state machine, access log |
| Discharge core | `test_discharges.py`, `test_documents.py`, `test_extraction.py` | CRUD, isolation, uploads, pipeline, versions, confirm, verify |
| Care plan | `test_medications.py`, `test_followups.py` | schedules, logs, adherence math, transitions, reschedule |
| Content | `test_guides.py`, `test_warnings.py` | guide review flow, deterministic warning engine |
| Platform | `test_notifications.py`, `test_analytics.py`, `test_admin.py` | reminders, aggregates, administration |
| Security | `test_security.py` | CORS, cookie flags, tampered tokens, enumeration, injection, rate limit |
| End-to-end | `test_journey.py` | the whole discharge workflow through the API |
| Stage 1 recovery | `test_recovery.py` | check-ins, symptoms, pain labels, measurement validation, wound photos, isolation, consent, warning integration, edit history |
| Stage 1 timeline | `test_timeline.py` | aggregation, ordering, filters, pagination, overview maths, milestones |
| Stage 1 PDF | `test_pdf.py` | English/Bangla rendering, authorization, section filter, audit |
| Stage 1 assistant | `test_assistant.py` | conversation privacy, mocked DxGPT, unsafe-answer screening, emergency short-circuit, provider fallbacks, context isolation, rate limit |
| Stage 1 shared care | `test_shared_care.py` | assign/accept/complete, consent checks, revocation, history, invalid transitions |
| Frontend | `frontend/src/**/*.test.ts(x)` | i18n parity/fallback, markdown safety, status labels |

Tests never call the real Groq API - AI paths are monkeypatched. The test database is
`TEST_DATABASE_URL` (default `postgresql+psycopg://postgres:postgres@localhost:5432/dischargebridge_test`);
it is truncated before every test and migrated once per session.

## Browser end-to-end (Playwright)

`frontend/e2e/` contains two automated journeys (`npm run test:e2e`), run against the live dev servers:

- `patient.spec.ts` - sign up through the form, recovery check-in with a symptom, timeline aggregation, assistant page, PDF download of a record.
- `caregiver.spec.ts` - API setup (consent + assigned task), caregiver sign-in, "Assigned to me", accept, complete with a note, then consent revocation hides the task.

One-time setup: `npx playwright install chromium`. Both servers must be running, and local auth/API rate limits need headroom when the suite is run repeatedly (the defaults are intentionally strict). The manual checklist below was also used against the running app:

1. Open `/` - the landing page renders, no console errors besides the expected
   `401` from the initial session probe.
2. Create an account - you land on `/app` with your name and live counts.
3. Add a discharge record, paste text, press **Read pasted text** - the extraction
   appears with source snippets and a "needs human review" badge.
4. Confirm it - medicines, follow-up and tasks appear in the plan.
5. Tick a dose in **Medicines** - the status changes and adherence updates.
6. Switch language to বাংলা - labels change, no missing-key text appears.
7. Invite a caregiver with a second account - accept as the caregiver, open the
   record, then revoke - the caregiver immediately gets a 404.
8. Sign out - protected pages redirect to sign-in.
9. Stage 1: open **Recovery tracker**, **Recovery timeline** and **AI assistant**
   - each renders with no console errors (verified live).

## Known unverified areas

- Live Groq interpretation (no API key in this environment).
- SMTP email delivery.
- Image OCR on real photos (depends on Tesseract being installed).
