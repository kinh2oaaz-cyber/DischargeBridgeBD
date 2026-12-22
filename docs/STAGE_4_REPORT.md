# Stage 4 Report - Personalised Recovery & Trust

**Date:** 2026-12-22 · **Project:** DischargeBridge BD · **Database:** Supabase PostgreSQL 17.12

## 1. Features implemented

### Personalised recovery insights (Feature 1) - complete
- `GET /api/v1/recovery/insights?days=30&patient_id=` computes deterministic observations from the patient's own data: check-in count, reported-pain trend, repeated symptoms, recovery-activity completion, medicine-log activity, check-in gaps and explicit "not enough information yet" states.
- Observations are structured (`key`, `severity`, `params`); the frontend owns the English/Bangla wording.
- A fixed disclaimer states these are observations from recorded information - not a medical assessment - and cannot tell whether recovery is normal.

### Trusted AI answers (Feature 2) - provenance complete
- Assistant messages now carry provenance labels: `patient_record` only when patient context was actually sent to the provider, otherwise `general_information`, followed by real provider citations.
- Answers touching medicines (or screened as unsafe) are flagged `verify_with_professional` and shown with a "verify with your doctor" note.
- Unsafe treatment advice is still replaced by a safe fallback; the emergency path still never waits for the AI.

### Improved medicine adherence (Feature 3) - complete
- Missed/skipped doses can record a reason (`forgot`, `unavailable`, `unwell`, `unclear_instructions`, `intentional`, `other`) plus a note - optional, never forced.
- `GET /medications/history` shows the chronological activity with reasons.
- `PATCH /medications/logs/{log_id}` corrects accidental entries; the audit log keeps before/after. Professionals with access cannot alter patient records (403); others get 404.
- The app never suggests an extra dose for a missed one.

### Transparent warning experience (Feature 4) - explanation added
- Warning results now include the rule's own explanation (`description_en/bn`) and the UI shows "Why this appeared" next to the title, level, action and source.
- Severity still comes from the deterministic engine only; AI never changes it.

### Clinical review readiness (Feature 5) - governance complete
- `POST /warnings/rules/{rule_id}/review` and the extended `POST /guides/{id}/review` support approve / reject / comment / retire.
- **Approval requires a verified professional**; an administrator can comment, reject or retire but never approve (403).
- Review records now store the reviewer's role and the review round (`clinical_reviews.reviewer_role`, `content_version`), and `GET /guides/{id}/reviews` / `GET /warnings/rules/{id}/reviews` expose the approval history.
- Retired content disappears from public listings.

## 2. Existing functionality reused

Recovery check-ins and symptoms, medication orders/schedules/logs, care tasks, warning rules and engine, clinical reviews, consent/authorization helpers, audit logging, notifications, the DxGPT client, the translation registry and the existing admin review queue.

## 3. Backend modifications

- `app/services/insights.py` (new), `GET /recovery/insights`.
- `medication_logs.reason`, `PATCH /medications/logs/{id}`, `GET /medications/history`.
- Assistant provenance labels and `mentions_medication` screening.
- Warning-rule review/history endpoints; guide retire/history; approval restricted to clinicians.
- `clinical_reviews.reviewer_role` / `content_version`.
- Tests: `test_insights.py` (5), plus additions in `test_medications.py`, `test_assistant.py`, `test_guides.py`, `test_warnings.py`.

## 4. Frontend modifications

- Recovery page: insights card.
- Medicines page: skip-reason modal, correction modal, medicine history section.
- Assistant: provenance labels, verify note.
- Warning panel and warnings page: "Why this appeared".
- New `stage4` / `stage4.bn` translation namespaces (parity-tested).

## 5. Database migrations

| Migration | Change | Applied |
|---|---|---|
| `6fec2ca8a314` | `medication_logs.reason` + CHECK | test DB, then Supabase |
| `106ce4a23cb8` | `clinical_reviews.reviewer_role`, `content_version` | test DB, then Supabase |
| `f02a0e514c59` | `clinical_reviews.action` allows `retire` | test DB, then Supabase |

All incremental and reversible; no data was dropped.

## 6. Security review

- Every new endpoint reuses the existing patient-access rules (owner, consented caregiver, hospital-scoped professional, admin); cross-user access is 404 and non-owner reads are audited.
- Log corrections are audited with before/after and refused for professionals who merely have record access.
- Review approval is refused for administrators, and reviewer identity/role is recorded.
- The assistant never receives another patient's context (tested), and no clinical text is written to the audit log.
- Supabase RLS remains enabled on all public tables with no permissive policies; the backend connects as a BYPASSRLS role.

## 7. Tests executed

Full backend suite, frontend unit tests, TypeScript, production build, Ruff and four Playwright journeys.

## 8. Test results

```
Backend pytest    220 passed
Frontend vitest    12 passed
Playwright E2E      4 passed   (patient, caregiver, emergency QR, Stage 4)
TypeScript         clean
Production build   success
Ruff               clean
```

A latent bug was found and fixed during this pass: `HTTPException` was used but not imported in the medication correction endpoint (the 403 branch would have raised a NameError). It is now imported and the branch has a test.

## 9. Manual verification

```powershell
cd "C:\work station\DischargeBridge BD\backend"; $env:PYTHONPATH=''; uv run python -m uvicorn app.main:app --port 8000
cd "C:\work station\DischargeBridge BD\frontend"; npm run dev
```
1. Sign in as a patient, open **Recovery tracker** - the insights card explains what it can see (or says there is not enough data).
2. Submit three check-ins with decreasing pain - the card reports the reported-pain decrease.
3. Open **Medicines**, press **Skipped**, choose a reason and save - the history shows the reason; press the pencil to correct it to "Taken" and confirm the audit entry exists.
4. Cause a warning (e.g. notes "chest pain") - the warning shows why it appeared.
5. Sign in as a professional and open a guide review - approving works, but an administrator's approve returns 403.

## 10. Known limitations

- Insights are descriptive only (simple averages, counts) - no statistical test and no symptom-level trend line.
- The assistant's answer text is still the provider's; only provenance is labelled.
- Bangla voice recognition depends on the device.
- DxGPT is mocked in automated tests.
- Remote Supabase latency (~2-4 s per API call) makes pages feel slow.

## 11. Outstanding work

- Playwright coverage of the warning-explanation and correction flows (the Stage 4 journey covers skip-reason and insights).
- Assistant answer classification by *content* (currently by provenance and topic screening).
- Clinical reviewer qualification records beyond role/verification.
- Offline queueing (deliberately deferred: no patient-data caching without a threat model).

## 12. Clinical review status

Warning rules and recovery guides remain `in_review` except where a verified professional approves them through the new endpoints. No content was auto-approved, and no reviewer was fabricated.

## Readiness classification

**Ready for internal demonstration.** The Stage 4 features are implemented and tested, but the application is not ready for real-patient deployment without clinical review, regulatory assessment and latency work.
