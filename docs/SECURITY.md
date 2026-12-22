# Security

This document describes how DischargeBridge BD protects accounts and patient data. It reflects the code in this repository, not an aspiration.

## Authentication

| Concern | Implementation |
|---|---|
| Access token | Short-lived HS256 JWT (30 min default) sent as `Authorization: Bearer`. The frontend keeps it **in memory only** - never localStorage. |
| Refresh token | Opaque random string (48 bytes), stored server-side **only as SHA-256 hash** in `auth_sessions`, delivered as an **HttpOnly** cookie (`dbbridge_refresh`, path `/api/v1/auth`). |
| Rotation | Every refresh revokes the used session and issues a new one. |
| Revocation | Logout, password change/reset and admin deactivation revoke sessions in the database; the API checks them live. |
| CSRF | API calls use the Bearer header (not cookies). The refresh endpoint rejects cross-site `Origin` headers and the cookie is `SameSite=Lax` in development / `None`+`Secure` in production. |
| Passwords | bcrypt hashes (72-byte limit enforced). Minimum 8 characters. |
| Reset tokens | Random, stored hashed, single-use, 24-hour expiry; a reset revokes every session. |
| Enumeration | Login errors are generic; "forgot password" always returns the same message. |

## Authorization

Roles: `patient`, `caregiver`, `professional`, `hospital_admin`, `system_admin`. Rules are enforced server-side on every request (`app/services/authz.py`, `app/services/records.py`):

- **patient** - own data only.
- **caregiver** - a patient's data only while an `active` consent with the matching scope exists (`discharges`, `medications`, `followups`, `tasks`, `guides`).
- **professional** - only patients with discharge records at their own (verified) hospital.
- **hospital_admin** - de-identified aggregates only; no identifiable clinical records.
- **system_admin** - administration; clinical access is audited.

Cross-user reads of patient resources return **404** so the API never reveals that another user's record exists. Role-gated staff actions return **403**. Self-registration is limited to patient/caregiver; professionals and admins are provisioned by an administrator.

## Data protection

- Uploaded documents are stored **outside the web root** as `<uuid>/<sha256><ext>`; the original filename is kept only in the database and is never used to build a filesystem path. Downloads re-check that the resolved path is inside the storage root.
- Uploads are validated by declared type **and** magic bytes (PDF header, Pillow image decode) and a maximum size (`MAX_UPLOAD_MB`, default 10 MB).
- Responses never include password hashes or tokens.
- Audit logs scrub passwords, tokens, secrets, cookies and authorization headers before storage.
- The AI provider key is read from the server environment only; it is never sent to the browser.
- The UI stores only the language choice in localStorage.

## Audit trail

`audit_logs` records registrations/logins, consent changes, document uploads/deletes, interpretations, corrections, confirmations, verifications, medication stop/corrections, appointment changes, warning events, guide reviews and administrative changes - with actor, IP, request id and before/after values (scrubbed).

Patients can see who accessed their data (`GET /api/v1/consents/{patient_id}/access-log`).

## Hardening

- Security headers on every response: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Content-Security-Policy: frame-ancestors 'none'`, and HSTS in production.
- CORS uses an explicit origin allow-list (never `*` when credentials are enabled).
- Rate limits: auth endpoints per IP+email, AI interpretation per user, general API per IP (in-process buckets).
- Input is validated with Pydantic on every endpoint; SQL is parameterised through SQLAlchemy.
- In production the app refuses to start with the default `SECRET_KEY`.

## Stage 1 additions

- **Recovery data** (`symptom_checkins`, `symptom_entries`, `wound_observations`, assistant tables) is protected by the same rules: owner, consented caregiver, hospital-scoped professional or admin; cross-user access is 404.
- **Wound photos** are validated like documents (JPG/PNG magic bytes and Pillow decode), stored outside the web root and served only through an authenticated, access-checked endpoint.
- **Assistant conversations** are private to their owner; another account gets 404 for both reading and writing.
- **Shared care actions re-check consent live**: a caregiver whose consent was revoked cannot accept or complete a task even if it was assigned before revocation.
- **PDF generation** is authorized per request and audited; no permanent public URL exists.
- Task assignment requires an active `tasks` consent, and the target must be a caregiver account.

## Supabase database (verified)

The application database is Supabase PostgreSQL 17 in `eu-west-1`, reached through the session-mode pooler with SSL (`sslmode=require`). Verified on 2026-12-21:

- All **31 public tables have Row Level Security enabled** and there are **no permissive policies**.
- The `anon`/`authenticated` roles have default grants, but RLS denies every row: a live PostgREST request with the anon key returned `[]` for `users`, `discharge_records`, `assistant_messages` and `recovery_guides`.
- The backend connects as the `postgres` role, which has `BYPASSRLS`, so app authorization is unaffected.
- The `service_role` key bypasses RLS and must never reach the frontend.
- No Supabase keys are used by the frontend; the app has its own JWT authentication.

If the project ever uses Supabase Auth/PostgREST directly, explicit RLS policies must be added per table and reviewed first.

## Known gaps (honest list)

- No multi-factor authentication.
- Rate limiting is in-process (single instance); a multi-instance deployment needs a shared store (e.g. Redis).
- No encryption of documents at rest beyond the operating system/disk; production should use disk encryption and restricted directory permissions.
- Access tokens stay valid until expiry (30 min) after a password change; refresh sessions are revoked immediately.
- No automated dependency-vulnerability scanning is wired into CI yet.
- HIPAA/GDPR-style formal compliance has **not** been assessed; this is a product-level implementation of good practice, not a certification.

## Reporting a problem

If you find a vulnerability, please open a private report with the project maintainer rather than a public issue.
