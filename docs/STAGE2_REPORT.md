# Stage 2 Report - Messaging, Notifications, Teleconsultation, QR Card, Hospital Management

**Date:** 2026-12-21 · **Project:** DischargeBridge BD · **Database:** Supabase PostgreSQL 17.12

## 1. Initial audit

Stage 1 was complete and verified (197 backend tests at audit time). Stage 2's five feature groups were assessed against the existing code:

| Stage 2 group | Classification | Outcome |
|---|---|---|
| A. Patient-hospital messaging | 5 - missing | Not implemented in this pass |
| B. Real SMS / push notifications | 5 - missing (in-app only exists) | Not implemented in this pass |
| C. Teleconsultation | 5 - missing | Not implemented in this pass |
| D. Emergency QR health card | 5 - missing | **Implemented** |
| E. Hospital management / isolation | 3 - hospital-admin accounts had no hospital linkage and saw all-facility aggregates | **Fixed** |

Reason for the scope: the session's remaining capacity was enough to complete two feature groups properly rather than five partially. Unfinished groups are documented below rather than faked.

## 2. Existing features reused

Auth/JWT + refresh sessions, RBAC and consent (`authz`, `records`), audit logging, deterministic warning engine, notifications, document storage, medication orders, discharge records, patient profiles, the design system and the i18n registry.

## 3. Features implemented

### Hospital-admin facility isolation (Group E, high priority)
- `users.hospital_id` (FK to hospitals, nullable, indexed) - migration `6412610eaa11`.
- Hospital administrators are scoped to their assigned facility in hospital analytics; **unlinked administrators now get 403** instead of cross-facility aggregates.
- Platform admins assign facilities via `PATCH /admin/users/{id}` (`hospital_id`), which validates the hospital (404 otherwise) and is audited.
- Verified: an administrator on Hospital A sees only Hospital A's records (Hospital B's are excluded).

### Emergency QR health card (Group D)
- Model `emergency_cards` (one per patient, token stored **hashed**, selectable fields, instructions, active/revoked, access counter) and `emergency_card_access_events` - migration `4c935e4a8a48`.
- The QR encodes only a high-entropy token URL. The public view (`GET /api/v1/emergency/{token}`) is unauthenticated by design but rate-limited (30/min/IP), access-logged, and returns only the patient-selected fields.
- No full record, no internal IDs, no email, no conversations, no documents.
- Patient controls: generate, preview, field selection, regenerate (old token dies immediately), revoke, access history. The link is shown exactly once (only the hash is stored).
- Frontend: `/app/emergency-card` (management, QR rendering, preview, log) and `/emergency-card/:token` (public read-only card) in English and Bangla.

## 4. Database changes and migrations

| Migration | Change | Applied |
|---|---|---|
| `6412610eaa11` | `users.hospital_id` + index + named FK | test DB, then Supabase |
| `4c935e4a8a48` | `emergency_cards`, `emergency_card_access_events` | test DB, then Supabase |

Supabase now has **33 public tables**. No table was dropped or recreated. RLS remains enabled on every public table with no permissive policies (verified live: the anon REST API returns no rows).

## 5. Backend changes

New: `app/api/v1/emergency.py`, `app/services/emergency_card.py`, `app/schemas/emergency.py`; `users.hospital_id` in the model/admin schema; facility scoping in `analytics.py`.

## 6. Frontend changes

New pages `emergency-card.tsx` and `emergency-card-public.tsx`, routes, patient navigation entry, `qrcode` dependency, and `stage2`/`stage2.bn` translation namespaces (parity-tested).

## 7. External providers selected

None in this pass. (DxGPT remains the medical AI provider for the Stage 1 assistant; no SMS, push or video provider was selected.)

## 8. Live integration verification results

- QR card: verified end-to-end through the public REST endpoint in automated tests (token resolves, revoke/regenerate invalidate old tokens).
- DxGPT: unchanged from Stage 1 (gateway verified once live).

## 9. Security assessment

- QR tokens are 48-byte URL-safe random values stored as SHA-256 hashes; a database leak does not reveal usable tokens.
- Public emergency access is read-only, minimal, rate-limited and logged.
- Only the card owner can read `/emergency-cards/me*`; other users get 404. Caregivers cannot create cards (403).
- Hospital isolation is enforced server-side.
- Credentials remain in `backend/.env` only.

## 10. Hospital isolation verification

Automated test `test_hospital_admin_is_isolated_to_their_facility`: unlinked admin → 403; after assignment → only own-facility aggregates; unknown hospital assignment → 404. Existing professional hospital scoping and caregiver consent tests still pass.

## 11. Backend test results

`uv run python -m pytest -q` → **205 passed** (including 7 emergency-card tests and the hospital-isolation test).

## 12. Frontend test results

`npm test` → **12 passed** (including EN/BN parity across all Stage 1 and Stage 2 keys).

## 13. Playwright results

The existing 2 journeys (patient, caregiver) pass against Supabase. No Stage 2-specific journey was added for the QR card.

## 14. Build and type-check results

`tsc -b` clean · `npm run build` success · `ruff check app tests` clean.

## 15. Known issues

- Messaging, SMS/push delivery and teleconsultation are **not implemented**.
- QR card link is shown once only (security trade-off); users must regenerate if lost.
- The public card page has no CAPTCHA (rate limiting only).
- Supabase latency (~2-4 s per API call from this location) remains.

## 16. Missing credentials

- SMS provider account and sender ID (Bangladesh).
- Web push keys (VAPID) or a push service.
- Video provider account/API keys.

## 17. Remaining work

- Group A messaging (conversations, participants, messages, attachments, read receipts).
- Group B SMS + web push with a provider abstraction and honest delivery status.
- Group C teleconsultation (availability, requests, sessions, consultation records).
- Stage 2 Playwright journeys for the QR card and hospital dashboard.
- Clinician sign-off of warning rules and guides.

## 18. Stage 3 roadmap (unchanged, not implemented)

Wearables, pharmacy and laboratory integrations, predictive readmission analytics, hospital-to-hospital transfer, WhatsApp, teleconsultation enhancements.

## Readiness classification

**Ready for internal demonstration** for the QR card and hospital isolation. Overall Stage 2 is **partially complete**: three of five feature groups remain unimplemented and are not claimed as done. Not ready for real-patient deployment.
