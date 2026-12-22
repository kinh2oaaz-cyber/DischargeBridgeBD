# Security and Privacy Review

**Date:** 2026-12-22 · **Scope:** the current DischargeBridge BD application (Stages 1-4 + reformation) · **Method:** code inspection, running test suite, live checks against Supabase.

## 1. Authentication

| Control | Implementation | Status |
|---|---|---|
| Password storage | bcrypt, 72-byte limit enforced | Verified |
| Access token | short-lived HS256 JWT, memory only in the browser | Verified |
| Refresh token | opaque, SHA-256 hashed in `auth_sessions`, HttpOnly cookie, rotated on every use | Verified |
| Revocation | logout, password change/reset, admin deactivation | Verified by tests |
| Reset tokens | random, hashed, single-use, 24 h | Verified by tests |
| CSRF | Bearer header for API calls; refresh rejects cross-site Origin | Verified |

## 2. Authorization

- Roles: patient, caregiver, professional, hospital_admin, system_admin.
- Patient resources: owner, caregiver with an **active consent covering the scope**, hospital-scoped verified professional, or admin. Everyone else receives **404** (existence is hidden).
- Staff-only actions return **403**.
- Hospital administrators are isolated to their assigned facility (`users.hospital_id`) and get 403 when unlinked - verified by an automated test.
- Caregiver consent is re-checked on every read and on task accept/complete, so revocation takes effect immediately - verified by automated tests and the caregiver Playwright journey.
- Clinical approval endpoints refuse administrators (only verified professionals can approve) - verified.

## 3. Database (Supabase)

- The backend connects as the `postgres` role over the session pooler with SSL. That role has `BYPASSRLS`, so application-level authorization is the real control - this is documented rather than hidden.
- RLS is **enabled on every public table** with **zero policies**. A live request to the PostgREST API with the `anon` key returned `[]` for `users`, `discharge_records`, `assistant_messages` and `recovery_guides`.
- The `service_role` key is not used by this application and must never reach the frontend.
- The frontend does not use Supabase keys at all; authentication is the application's own.

## 4. API surface

| Area | Control |
|---|---|
| Input validation | Pydantic v2 on every endpoint |
| SQL injection | SQLAlchemy parameterised queries; search inputs tested |
| XSS | React escaping; the markdown renderer never injects HTML (unit-tested) |
| Rate limiting | Auth per IP+email, AI per user, general per IP |
| Uploads | Declared type **and** magic bytes, Pillow decode, size limit, stored outside the web root as `<uuid>/<sha256><ext>` |
| File downloads | Auth + access check on every request; resolved path must stay inside the storage root |
| Error disclosure | Central handler returns a generic 500 envelope; no tracebacks to clients |
| Security headers | nosniff, DENY, no-referrer, Permissions-Policy, COOP, CSP frame-ancestors, HSTS in production |
| CORS | Explicit allow-list, never `*` with credentials |

## 5. Emergency QR card

Token: 48 random bytes, stored **only as a SHA-256 hash**. Public read is rate-limited (30/min/IP), access-logged, field-selected by the patient, revocable and regenerable; the old token dies immediately. The public view returns only name/blood group/contact/medicines/discharge/instructions - never e-mail, IDs, documents or conversations. Verified by automated tests and a Playwright journey.

## 6. AI data handling

- The DxGPT key is server-side only.
- Patient context is minimised (1500-character cap) and only for a patient the caller may access; a test asserts another patient's medicine never appears in the request.
- Provenance labels (`patient_record` / `general_information`) are recorded only when true.
- Unsafe treatment advice is screened and replaced; the emergency path is deterministic and independent of AI.
- Automated tests use synthetic data with the provider mocked. No identifiable patient data was sent to any AI service during this work.

## 7. Privacy

- Data minimisation: the QR card, the assistant context and analytics aggregates only expose what is needed.
- Retention/deletion: soft deletes; assistant conversations can be deleted by their owner; documents are deleted with their record.
- Audit logs scrub passwords, tokens, secrets and cookies.
- Uploaded documents live outside the web root.

## 8. Secrets

- All credentials are in `backend/.env`, which is git-ignored.
- A scanner checked all 241 files that would be committed against the real values in `.env`: **0 hits**.
- The Supabase personal access token and the database password were pasted/configured during this session; they are not in any file that will be committed. **Recommendation: rotate the Supabase access token and the DxGPT key once the deployment is stable**, since both appeared in chat.

## 9. Findings

**Critical:** none found.
**High:** none found.

**Medium (open):**
- No multi-factor authentication.
- Rate limiting is in-process (single instance) - use a shared store when scaling.
- No automated dependency-vulnerability scanning in CI.
- Remote Supabase latency makes timeouts more likely; timeouts are handled but not tuned.

**Low:**
- Access tokens remain valid up to 30 minutes after a password change (refresh sessions are revoked immediately).
- Documents are protected by OS/disk permissions only, not application-level encryption at rest.

## 10. Compliance statement

No claim of HIPAA, GDPR or Bangladesh regulatory compliance is made. This review is an engineering assessment, not a certification or legal opinion.
