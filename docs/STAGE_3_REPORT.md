# Stage 3 Report - Intelligent Recovery Experience

**Date:** 2026-12-22 · **Project:** DischargeBridge BD · **Database:** Supabase PostgreSQL 17.12

## 1. Features implemented

**Unified Today experience (the Stage 3 priority) - complete.**
- New `GET /api/v1/today` aggregates the patient's day from existing records: medicine slots (done / pending / overdue), care tasks due today or overdue, today's follow-ups, the daily check-in, open warnings and the next appointment.
- It writes nothing - actions use the existing medicine-log and task-status endpoints.
- The patient home now renders the Today panel (with quick actions) instead of the old card grid: overdue items first, then pending by time, then completed.
- Patients can mark a medicine taken or a task done directly from Today, and jump to the check-in when it is still pending.

## 2. Existing features reused

Medication orders/schedules/logs, care tasks, follow-ups, recovery check-ins, the warning engine, consent/authorization helpers, audit logging, the notification service, the patient profile and the bilingual translation registry. No duplicate records were created.

## 3. Backend changes

- `app/services/today.py` - aggregation with an injectable `now` (deterministic tests).
- `app/api/v1/today.py` - the endpoint, access-checked like every patient resource, auditing non-owner reads.
- `tests/test_today.py` - 4 tests: classification and ordering, check-in completion, endpoint isolation (404 for another patient), caregiver consent.

## 4. Frontend changes

- `src/components/TodayPanel.tsx` - the Today UI with direct completion actions.
- `src/pages/dashboard.tsx` - patients see Today; caregivers keep the shared-patient dashboard.
- `src/components/ui/StatusBadge.tsx` - `overdue` status.
- `src/i18n/namespaces/stage3.ts` / `stage3.bn.ts` - English and Bangla copy.

## 5. Database migrations

None. Stage 3 aggregates existing tables; no schema change was needed.

## 6. Security changes

No new surface: `/today` reuses the same authorization as other patient endpoints (owner, consented caregiver, hospital-scoped professional, admin), cross-user access returns 404, and non-owner reads are audited.

## 7. Tests executed

- `uv run python -m pytest -q` (full backend suite)
- `npm test` (frontend unit)
- `npx tsc -b`, `npm run build`
- `npm run test:e2e` (Playwright: patient, caregiver, emergency QR)
- `uv run ruff check app tests`

## 8. Test results

```
Backend pytest    209 passed
Frontend vitest    12 passed
Playwright E2E      3 passed
TypeScript         clean
Production build   success
Ruff               clean
```

A time-dependent assertion in the timeline test (an 08:00 slot that is not "due" before 08:00 UTC) was found by the full run and fixed to use 00:00.

## 9. Known limitations

- Today does not yet show a symptom-trend insight or a "missed dose reason" flow.
- Voice input depends on the browser's speech recognition; Bangla recognition is often unavailable, and the app says so.
- The service worker caches only static assets - there is deliberately no offline patient-data cache.
- The assistant's answers were not clinically evaluated; DxGPT is mocked in automated tests.

## 10. Outstanding work

- Personal recovery insights (trend sentences, not just charts).
- Explicit "general information vs your discharge instructions" labelling in assistant answers.
- Offline form queueing with a documented threat model (currently out of scope by design).
- Clinician sign-off of warning rules and guides.

## 11. Manual verification instructions

```powershell
cd "C:\work station\DischargeBridge BD\backend"; $env:PYTHONPATH=''; uv run python -m uvicorn app.main:app --port 8000
cd "C:\work station\DischargeBridge BD\frontend"; npm run dev
```
1. Sign in as a patient and open the home page - Today lists medicines, tasks, check-in and warnings with counts.
2. Add a medicine with a daily time and a task due today (Medicines / Care tasks pages).
3. Return home - both appear; press **Done** on each - status becomes done and the counts update.
4. Open **Record** on the check-in item, submit a check-in, return - it is marked done.
5. Switch to বাংলা - Today and its statuses are translated.
6. Sign in as a caregiver with consent - the shared patient's day is visible; without consent, access is denied.

## Readiness classification

**Ready for internal demonstration.** The Today experience is implemented, tested and verified end-to-end. The remaining Stage 3 items are improvements, not broken features, and the application is not ready for real-patient deployment without clinical review.
