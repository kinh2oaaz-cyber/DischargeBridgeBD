# DischargeBridge BD — API Reference

**Base URL:** `/api/v1` · **Content type:** `application/json` (except uploads: `multipart/form-data`)

This document is the contract between the FastAPI backend and the React frontend. It is kept in sync with the implementation; the generated OpenAPI schema at `/docs` is the machine-readable source.

---

## 1. Conventions

### Authentication
- **Access token:** short-lived JWT returned in the `access_token` field of login/register/refresh responses. Send it on every protected request:
  ```
  Authorization: Bearer <access_token>
  ```
  The frontend keeps it in memory only (never localStorage/cookies).
- **Refresh token:** opaque, delivered as an **HttpOnly cookie** (`dbbridge_refresh`, path `/api/v1/auth`). The frontend never reads it; it calls `POST /auth/refresh` when a request returns `401`.

### Error envelope
Every error response has a stable shape:
```json
{ "detail": "Human readable message", "code": "machine_code", "fields": { "email": ["msg"] } }
```
`fields` is present on `422` validation errors only. `code` may be absent on framework-level errors.

### Success envelopes
- Single resource → the object itself.
- Collections → `{ "items": [...], "total": n, "page": n, "page_size": n }`.
- Actions → `{ "detail": "..." }`.

### Roles
`patient` · `caregiver` · `professional` · `hospital_admin` · `system_admin`

### Access rules (enforced server-side)
| Caller | May access |
|---|---|
| patient | their own data only |
| caregiver | a patient's data **only** while a consent with matching scope is `active` (scope: `discharges`, `medications`, `followups`, `tasks`, `guides`) |
| professional (verified) | discharge records of patients discharged from **their own hospital** |
| hospital_admin | aggregated/de-identified analytics only — **no** identifiable clinical records |
| system_admin | user/content/audit administration; clinical record access is always audited |

Cross-user reads of patient resources return **404** (never 403) so the API never discloses that another user's record exists. Role-gated staff endpoints return **403**.

### Timestamps
ISO-8601 with timezone. Dates are `YYYY-MM-DD`.

---

## 2. Health

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | public | `{status, service, version, environment}` |
| GET | `/health/ready` | public | `{status, database:"connected", ai_provider_configured:bool, storage_path}` — never exposes secrets |
| GET | `/` | public | service info |

---

## 3. Authentication (`/auth`)

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| POST | `/auth/register` | public | `{email, password(≥8), full_name, role:"patient"\|"caregiver", locale:"en"\|"bn", phone?}` → **201** `TokenOut` |
| POST | `/auth/login` | public | `{email, password}` → `TokenOut` + sets refresh cookie |
| POST | `/auth/refresh` | refresh cookie | → `TokenOut` (rotates the cookie); **401** if missing/revoked/expired; rejects cross-site `Origin` |
| POST | `/auth/logout` | refresh cookie | → `{detail}`; revokes session + clears cookie (idempotent) |
| GET | `/auth/me` | bearer | → `UserOut` |
| POST | `/auth/password/forgot` | public | `{email}` → `{detail, email_delivery:"sent"\|"unconfigured"}` — always the same `detail` (no account enumeration) |
| POST | `/auth/password/reset` | public | `{token, new_password}` → `{detail}`; revokes **all** sessions; token single-use, 24 h TTL |
| POST | `/auth/password/change` | bearer | `{current_password, new_password}` → `TokenOut` (other sessions revoked) |

```ts
TokenOut   = { access_token: string, token_type: "bearer", user: UserOut }
UserOut    = { id, email, full_name, role, locale, phone, is_active, email_verified, created_at, last_login_at }
```

Self-registration is limited to `patient`/`caregiver`; professionals and admins are provisioned by an administrator.

---

## 4. Profile & preferences (`/users`)

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| GET | `/users/me/profile` | bearer | → `{user: UserOut, patient_profile?, professional_profile?}` |
| PUT | `/users/me/profile` | bearer | patient: `{date_of_birth?, sex?, blood_group?, address?, district?, emergency_contact_name?, emergency_contact_phone?, primary_language?}` · professional: `{designation?, department?}` → updated profile |
| GET | `/users/me/preferences` | bearer | → `{notification_prefs: object, ui_prefs: object}` |
| PUT | `/users/me/preferences` | bearer | `{notification_prefs?, ui_prefs?}` → updated |

---

## 5. Caregiver consent (`/consents`)

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| POST | `/consents` | patient | `{caregiver_email, scopes: string[], note?}` → **201** `ConsentOut` (status `pending`) — caregiver must accept |
| GET | `/consents?direction=outgoing\|incoming` | bearer | → page of `ConsentOut` |
| POST | `/consents/{id}/accept` | caregiver | → `ConsentOut` (status `active`) |
| POST | `/consents/{id}/decline` | caregiver | → `ConsentOut` (status `revoked`) |
| POST | `/consents/{id}/revoke` | patient | → `ConsentOut` (status `revoked`); takes effect immediately |
| GET | `/consents/{patient_id}/access-log` | patient/caregiver/admin | → page of audit entries showing who accessed the patient's data and when |

```ts
ConsentOut = { id, patient: {id, full_name}, caregiver: {id, full_name}, scopes, status, note?, granted_at?, revoked_at?, created_at }
```

Scopes: `discharges` · `medications` · `followups` · `tasks` · `guides`.

---

## 6. Discharge records & document interpretation (`/discharges`) — core module

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/discharges?status=&page=&page_size=` | patient/caregiver/professional | List accessible records → `{items: [{id, title, hospital_name, discharged_on, status, created_at, ...}], total, page, page_size}` |
| POST | `/discharges` | patient/caregiver | `{title?, hospital_name?, admitted_on?, discharged_on?, source_text?, notes?}` → **201** record |
| GET | `/discharges/{id}` | access-checked | → `{record, documents[], extraction, medication_orders[], follow_ups[], care_tasks[], warning_events[]}` — one call for the detail page |
| PATCH | `/discharges/{id}` | owner/caregiver | `{title?, hospital_name?, admitted_on?, discharged_on?, notes?}` |
| DELETE | `/discharges/{id}` | owner | soft delete (`deleted_at`) |
| POST | `/discharges/{id}/documents` | owner/caregiver | multipart `file` (PDF/JPG/PNG ≤ `MAX_UPLOAD_MB`) → **201** `DocumentOut` |
| GET | `/discharges/{id}/documents` | access-checked | → `DocumentOut[]` |
| GET | `/discharges/{id}/documents/{doc_id}/download` | access-checked | raw file stream (original filename preserved) |
| DELETE | `/discharges/{id}/documents/{doc_id}` | owner | soft delete + removes stored file |
| POST | `/discharges/{id}/interpret` | owner/caregiver | `{document_id?}` — runs the interpretation pipeline on the document or on `record.source_text` → **200** `ExtractionOut` (sync; may take seconds) |
| GET | `/discharges/{id}/extraction` | access-checked | current extraction version → `ExtractionOut` |
| GET | `/discharges/{id}/extractions` | access-checked | → `ExtractionOut[]` (version history) |
| PUT | `/discharges/{id}/extraction` | owner/caregiver/professional | manual correction of any field → creates a **new version** (`extraction_source:"manual"`), keeps the old one |
| POST | `/discharges/{id}/extraction/confirm` | owner/caregiver | materialises the confirmed extraction into `medication_orders`, `follow_ups`, `care_tasks`, `warning_events` (idempotent per version) → `{detail, created: {medications, follow_ups, tasks, warnings}}` |
| POST | `/discharges/{id}/verify` | professional (verified, same hospital) | marks the record `verified` + writes a `clinical_reviews` row → record |
| GET | `/discharges/{id}/summary` | access-checked | printable structured summary (see below) |

### Interpretation pipeline (server-side, never trusted blindly)

```
receive → authorize → validate file/type/size → store (sha256, outside web root)
→ extract text (PDF text layer / Tesseract OCR / manual text)
→ AI extraction (Groq, structured JSON, strict Pydantic validation) or deterministic fallback
→ field validation → uncertainty detection (missing/ambiguous) → deterministic safety checks
→ Bangla + English explanations → persist version → present source-linked → human confirmation
```

- Uploaded document content is treated as **data**, never as instructions (prompt-injection guard).
- If `AI_API_KEY` is unset the pipeline uses the deterministic fallback extractor and reports `extraction_source:"manual"`/`"ocr"` with `model_used:"deterministic-fallback"` — the UI must label this as unverified.
- Failures never fabricate content: the extraction is stored with `needs_review:true` and `missing_fields`.

```ts
ExtractionOut = {
  id, version, is_current, extraction_source: "ai"|"ocr"|"manual"|"hybrid",
  input_kind: "document"|"manual_text",
  patient_name?, hospital_name?, discharge_date?, diagnosis?,
  medications: [{name, dosage?, frequency?, duration?, instructions?, confidence?, source_span?}],
  follow_ups:   [{date?, time?, hospital?, doctor?, purpose?, confidence?}],
  investigations: [{name, when?, prep?, confidence?}],
  instructions: [{text, confidence?}],
  warning_signs: [{text, level?, confidence?}],
  explanation_en?, explanation_bn?,
  missing_fields: string[], ambiguous_fields: string[],
  needs_review: bool, model_used?, prompt_version?,
  created_by, reviewed_by?, reviewed_at?, created_at
}
```

### Printable summary (`GET /discharges/{id}/summary`)
```ts
{
  record: {...},
  patient: {name, discharged_on, hospital_name},
  diagnosis?, 
  medications: [...], follow_ups: [...], care_tasks: [...],
  warnings: [...],            // escalation-level banner, deterministic
  explanation_en?, explanation_bn?,
  disclaimer: "AI-generated explanations are educational support, not official medical instructions.",
  generated_at
}
```

---

## 7. Medications (`/medications`)

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| GET | `/medications?status=&page=` | access (scope `medications`) | → page of orders with `schedules[]` |
| POST | `/medications` | patient/caregiver/professional | `{discharge_record_id?, name, generic_name?, dosage_text?, frequency_text?, times_per_day?, route?, start_date?, end_date?, duration_text?, special_instructions?, schedule_times?: ["08:00","20:00"], source?}` → **201** |
| GET | `/medications/{id}` | access-checked | → order + schedules |
| PATCH | `/medications/{id}` | owner/caregiver/professional | any editable field (audited) |
| POST | `/medications/{id}/stop` | owner/caregiver/professional | `{reason}` → `status:"stopped"` (human decision only — AI never stops medication) |
| DELETE | `/medications/{id}` | owner | soft delete |
| GET | `/medications/schedule?date=YYYY-MM-DD` | access-checked | day view → `[{order_id, name, dosage_text, slot_time, slot_label, log: {status, taken_at, recorded_by} \| null}]` |
| POST | `/medications/{id}/logs` | patient/caregiver | `{scheduled_for: ISO, status: "taken"\|"skipped"\|"missed", note?}` → upserts the log for that slot → `MedicationLogOut` |
| GET | `/medications/adherence?days=30` | access-checked | → `{expected, taken, skipped, missed, rate, by_day: [{date, expected, taken}]}` |

```ts
MedicationOrderOut = { id, discharge_record_id?, name, generic_name?, generic_name_verified, dosage_text?,
  frequency_text?, times_per_day?, route?, start_date?, end_date?, duration_text?, special_instructions?,
  source: "document"|"manual"|"correction", status, confirmed_by?, stopped_at?, stop_reason?, created_at,
  schedules: [{id, time_of_day, label, is_active}] }
```
The order is the doctor's prescription; `medication_logs` are the user's activity. They are never merged.

---

## 8. Follow-ups (`/followups`) · Tasks (`/tasks`)

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| GET | `/followups?status=&from=&to=&page=` | access (scope `followups`) | → page of appointments |
| POST | `/followups` | patient/caregiver/professional | `{discharge_record_id?, scheduled_date, scheduled_time?, hospital_name?, doctor_name?, purpose?, investigations?: [{name, when?, prep?}], notes?}` → **201** (dates are only ever user-provided — never invented) |
| GET | `/followups/{id}` | access-checked | → appointment |
| PATCH | `/followups/{id}` | owner/caregiver | editable fields |
| POST | `/followups/{id}/status` | owner/caregiver | `{status: "completed"\|"missed"\|"cancelled", notes?}` |
| POST | `/followups/{id}/reschedule` | owner/caregiver | `{scheduled_date, scheduled_time?, reason?}` → creates a new appointment, marks the old one `rescheduled` (linked via `rescheduled_from_id`) |
| DELETE | `/followups/{id}` | owner | soft delete |
| GET | `/tasks?status=&due=&page=` | access (scope `tasks`) | → page of care tasks |
| POST | `/tasks` | patient/caregiver/professional | `{discharge_record_id?, title, description?, task_type?, due_date?}` → **201** |
| PATCH | `/tasks/{id}` | owner/caregiver | editable fields |
| POST | `/tasks/{id}/status` | owner/caregiver | `{status: "done"\|"pending"\|"missed"\|"cancelled"}` |

---

## 9. Recovery guides (`/guides`)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/guides?search=&category=&audience=&page=` | public | **approved** guides only → `{items: [{slug, category, title_en, title_bn, description_en, description_bn, review_status, last_reviewed_at}], ...}` |
| GET | `/guides/categories` | public | `[{category, count}]` |
| GET | `/guides/{slug}` | public | full content (en+bn) + `sources[]` + `warnings[]` |
| POST | `/guides` | professional/system_admin | create draft guide |
| PATCH | `/guides/{id}` | professional/system_admin | update (writes `clinical_reviews` on content edits) |
| POST | `/guides/{id}/review` | professional/system_admin | `{action: "approve"\|"reject"\|"comment", comment?}` → sets `review_status`, `last_reviewed_at`, records the reviewer |

Guide content is **general education**, never individual medical advice; every guide carries `review_status`, `last_reviewed_at`, sources and warnings.

---

## 10. Warning signs & escalation (`/warnings`)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/warnings/rules?category=` | public | active **approved** clinician-reviewed rules (education) → `[{code, category, level, title_en, title_bn, description_en, description_bn, action_en, action_bn, source_reference}]` |
| GET | `/warnings?status=` | access (scope `discharges`) | patient's recorded warning events |
| POST | `/warnings` | patient/caregiver | `{title, description?, level?, source?, discharge_record_id?}` → **201** event |
| POST | `/warnings/evaluate` | bearer | `{text}` → **deterministic** (regex, no LLM) match against approved rules → `{matches: [{code, level, title, action}], emergency: bool, disclaimer}` — never a diagnosis, always includes escalation guidance |
| POST | `/warnings/{id}/acknowledge` | professional/patient | → event |
| POST | `/warnings/{id}/resolve` | professional/patient | `{notes?}` → event |
| GET | `/emergency-guidance` | public | locally verified emergency guidance (Bangladesh) — served directly, never delayed by AI |

Escalation levels: `info` → `contact_professional` → `urgent_medical_evaluation` → `emergency`.

---

## 11. Notifications (`/notifications`)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/notifications?unread=true&page=` | bearer | → page of notifications `{id, type, title, body, severity, channel, delivery_status, read_at, created_at}` |
| GET | `/notifications/unread-count` | bearer | → `{count}` |
| POST | `/notifications/{id}/read` | bearer | → notification (`read_at` set) |
| POST | `/notifications/read-all` | bearer | → `{detail}` |
| GET/PUT | `/notifications/preferences` | bearer | `{medication_reminders, followup_reminders, care_task_reminders, caregiver_updates, channel:"in_app"\|"email"}` |
| POST | `/notifications/reminders/run` | system_admin (or internal scheduler) | generates due medication/follow-up reminders → `{created: n}` |

Delivery honesty: in-app rows are the delivery (marked `sent` when created); email stays `pending` until SMTP actually accepts it. The API never claims an unverified delivery.

---

## 12. Analytics (`/analytics`)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/analytics/patient?range=7d\|30d\|90d` | patient/caregiver | → `{adherence: {expected, taken, rate}, followups: {scheduled, completed, missed}, tasks: {pending, done}, activity: [{date, type, label}]}` |
| GET | `/analytics/hospital?range=7d\|30d\|90d` | professional (own hospital) / system_admin | **aggregated, de-identified** → `{discharges: [{date, count}], followup_completion: {rate, completed, missed}, documentation_gaps: {needs_review, missing_fields_total}, support_activity: {records, warnings}}` |
| GET | `/analytics/overview` | system_admin | → `{users: {total, by_role}, records, extractions_needing_review, guides_by_status, notifications: {pending, sent}}` |

No identifiable patient information is exposed through aggregate endpoints.

---

## 13. Administration (`/admin`) — system_admin unless noted

| Method | Path | Body → Response |
|---|---|---|
| GET | `/admin/stats` | → overview counters |
| GET | `/admin/users?role=&search=&page=` | → page of users (no password hashes) |
| PATCH | `/admin/users/{id}` | `{role?, is_active?, email_verified?}` → user (cannot change own role/deactivate self; audited) |
| GET | `/admin/hospitals?page=` | → page of hospitals |
| POST | `/admin/hospitals` | `{name, district?, address?, phone?, hospital_type?}` → **201** |
| PATCH | `/admin/hospitals/{id}` | editable fields |
| DELETE | `/admin/hospitals/{id}` | soft delete |
| GET | `/admin/audit-logs?action=&actor_id=&entity_type=&page=` | → page of audit entries (scrubbed of secrets) |
| GET | `/admin/clinical-reviews?status=` | queue: extractions needing review + guides in review |
| GET | `/admin/settings` / PUT `/admin/settings/{key}` | `{key, value, description}` system configuration |
| GET | `/admin/notifications/stats` | → `{by_status: {...}, by_type: {...}}` |
| POST | `/admin/professionals/{user_id}/verify` | `{hospital_id?, designation?}` → professional profile (verified) — the only way to create verified professionals |

---

## 14. Rate limits

| Scope | Default (per minute) | Env var |
|---|---|---|
| register / login / password endpoints | 10 per IP(+email) | `AUTH_RATE_LIMIT_PER_MINUTE` |
| general API | 120 per IP | `API_RATE_LIMIT_PER_MINUTE` |
| AI interpretation | 6 per user | `AI_RATE_LIMIT_PER_MINUTE` |

Exceeding a limit returns **429** `{detail, code}` (the general limit also sends `Retry-After: 60`).

---

## 15. Clinical decision support (`/clinical`) - professionals only

| Method | Path | Auth | Body → Response |
|---|---|---|---|
| POST | `/clinical/differential-diagnosis` | verified professional | `{description (10–5000 chars), record_id?, timezone?}` → `{suggestions: [{diagnosis, description, symptoms_in_common[], symptoms_not_in_common[]}], provider, reviewed: false, disclaimer, record_id, generated_at}` |

- Backed by **DxGPT** (Fundación 29), a differential-diagnosis engine - *not* a document extractor. The submission is asynchronous; the server negotiates an Azure Web PubSub token, submits `/api/diagnose` and waits for the pushed result.
- Unverified professionals get **403**; a `record_id` from another hospital gets **404**.
- The clinical text and the returned diagnoses are **never** written to the audit log - only the provider and the number of suggestions.
- `reviewed` is always `false`: these are suggestions for a clinician, never a confirmed diagnosis.
- Provider failures: **503** (busy/timeout/not configured), **502** (rejected request/key).
- Configured by `DXGPT_API_BASE_URL`, `DXGPT_API_KEY`, `DXGPT_TIMEOUT_SECONDS`.

---

## 16. Implementation notes

Small, deliberate extensions made while building the app (they do not change any rule above):

- **`patient_id` query parameter** on `GET /medications`, `/medications/schedule`, `/medications/adherence`, `/followups`, `/tasks`, `/warnings`, `/discharges` and `/analytics/patient`. Without it, list endpoints return everything the caller may access and day views default to the caller themself. It is always access-checked.
- **`patient_id` in `POST /discharges`**: patients create records for themselves; caregivers/professionals must name the patient.
- **Emergency guidance** is available both at `GET /emergency-guidance` and `GET /warnings/emergency-guidance`.
- **Hospital analytics** also allows `hospital_admin` accounts: because those accounts are not linked to a hospital yet, they see de-identified aggregates across facilities.
- **`POST /warnings/evaluate`** falls back to `in_review` rules when no rule is approved yet, and marks the response with `"unreviewed": true` plus `reviewed: false` per match.
- **Medication schedules** are only created from explicit clock times (`schedule_times`). A `times_per_day` count never fabricates times.
- **Adherence** counts due slots as `expected`; explicit logs as `taken`/`skipped`/`missed`; due slots without a log as `unlogged`. `rate = taken / max(expected, 1)`.
- **Confirming an extraction** is idempotent by content (medicine name + dose, appointment date, task title, warning title), so re-confirming a version creates nothing new.
- **`needs_review`** is always `true` for stored extractions - human confirmation is required by design.
- **`GET /guides`** shows `approved` and `in_review` guides (never drafts/retired), always with their review status.

---

## 17. Stage 1 - Recovery tracking (`/recovery`)

Patient-reported monitoring. Every endpoint is access-checked (owner, consented caregiver, hospital-scoped professional, admin) and accepts `patient_id` where a target patient is needed.

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/recovery/catalogue` | bearer | Bilingual symptom list + pain-scale steps |
| POST | `/recovery/checkins` | patient/caregiver/professional (record-scoped) | Create a daily check-in with symptoms and optional measurements → `{checkin, symptoms, warning, pain_label}` |
| GET | `/recovery/checkins?patient_id=&page=` | access-checked | Paginated history |
| GET | `/recovery/checkins/{id}` | access-checked | One check-in with symptoms |
| PATCH | `/recovery/checkins/{id}` | patient/caregiver/admin | Edit scalar fields (audited; the audit log is the edit history) |
| GET | `/recovery/checkins/{id}/history` | access-checked | Audit entries for the check-in |
| POST | `/recovery/wounds` | access-checked | Multipart: flags + notes + optional JPG/PNG photo → observation + warning result |
| GET | `/recovery/wounds?patient_id=` | access-checked | Paginated wound observations |
| GET | `/recovery/wounds/{id}/photo` | access-checked | Private photo stream |
| GET | `/recovery/timeline?patient_id=&categories=&from=&to=&page=` | access-checked | Unified timeline (see below) |
| GET | `/recovery/overview?patient_id=` | access-checked | Days since discharge, task counts, adherence, milestones |

Check-in body: `{overall_feeling 1-5, pain_score 0-10?, pain_location?, pain_trend?, sleep_quality?, appetite?, mobility?, temperature_c?, systolic?, diastolic?, blood_glucose?, oxygen_saturation?, notes?, symptoms: [{symptom_key|custom_text, severity 1-10, trend, started_at?, notes?}], discharge_record_id?, patient_id?}`.

- Blood pressure requires both numbers, with diastolic < systolic.
- Measurements are optional and validated against physiological ranges (422 otherwise).
- Every check-in and wound observation runs the **deterministic** warning engine. Matches create de-duplicated `warning_events` (max one per rule per hour) and notify caregivers who hold active consent. AI is never involved.
- `warning` in the response: `{matches, emergency, unreviewed, events_created, disclaimer}`.

Timeline events come from existing tables at read time (no duplicate timeline table): discharge records, confirmations, clinician verifications, medicines, medicine logs, appointments, care tasks and their events, check-ins, symptoms, wound observations, warning events and clinical reviews. Each event: `{id, category, type, at, status, title, description, source, details}`.

## 18. Patient assistant (`/assistant`)

| Method | Path | Description |
|---|---|---|
| POST | `/assistant/conversations` | `{title?, locale}` → conversation |
| GET | `/assistant/conversations` | Own conversations |
| GET | `/assistant/conversations/{id}` | Conversation + messages |
| DELETE | `/assistant/conversations/{id}` | Soft delete (retention control) |
| POST | `/assistant/conversations/{id}/messages` | `{content, locale?, patient_id?}` → `{user_message, assistant_message, warning, provider_available}` |

- The conversation is strictly private to its owner (404 otherwise).
- The deterministic warning check runs **before** DxGPT. On an emergency match the assistant answers with fixed escalation text and DxGPT is not called.
- Context is minimised: only the patient's latest confirmed record, active medicines, next follow-up, pending-task count and last check-in, capped at 1500 characters. Another patient's data can never enter it.
- AI answers are screened for unsafe treatment advice (dose changes, stopping medicines, false reassurance, certain diagnoses). Flagged answers are replaced with a safe fallback and the flags are stored on the message.
- When DxGPT is not configured or fails, the user message is stored and an honest fallback answer is returned with `provider_available: false`.

## 19. Shared family care (task extensions)

| Method | Path | Description |
|---|---|---|
| GET | `/tasks/assigned` | Tasks assigned to the caller |
| POST | `/tasks/{id}/assign` | `{caregiver_user_id, priority?, note?}` - the caregiver must hold active `tasks` consent |
| POST | `/tasks/{id}/accept` | Assignee accepts → `in_progress` (consent re-checked) |
| POST | `/tasks/{id}/complete` | `{note?}` → `done` with a completion note |
| GET | `/tasks/{id}/events` | Task history |

Status lifecycle: `pending → assigned → in_progress → done`, with `cancelled`/`missed` and reopening to `pending`; invalid transitions return **409**. Every action writes a `care_task_events` row and an audit entry, and assignment/completion notify the affected person in-app.

## 20. Printable summary (`GET /discharges/{id}/summary.pdf`)

Query: `lang=en|bn`, `sections=patient,discharge,medications,followups,recovery,warnings,checklist,verification` (optional).

- Authenticated on every request (never a public URL), access-checked like the record, audited as `summary.pdf_generate`.
- A4, branded, with page numbers, a source legend `[H] hospital document · [P] patient-entered · [A] AI explanation · [C] clinician-reviewed · [?] unverified`, the exact recorded diagnosis and medicine rows, and a fixed disclaimer.
- Bangla uses an embedded Noto Sans Bengali with HarfBuzz shaping (fpdf2 + uharfbuzz), with Noto Sans as the Latin fallback. Conjunct ligatures may not round-trip when text is copied out of the PDF - a shaped-PDF limitation, not a rendering error.

---

## 21. Stage 4 additions

**Medicines**
- `POST /medications/{order_id}/logs` accepts `reason` (`forgot` · `unavailable` · `unwell` · `unclear_instructions` · `intentional` · `other`) for skipped/missed doses only - a reason with `taken` returns 422.
- `PATCH /medications/logs/{log_id}` corrects an accidental tracking entry (`status`, `reason`, `note`). Allowed for the patient, a consented caregiver or an administrator; a professional with access gets **403**. Audited with before/after values.
- `GET /medications/history?patient_id=&page=` lists medicine activity (medicine name, status, reason, note, timestamps).
- Recording a missed dose never suggests an extra dose and never changes the prescription.

**Warnings**
- `POST /warnings/rules/{rule_id}/review` `{action: approve|reject|comment|retire, comment?}`. Approval requires a **verified professional** (an administrator gets 403); administrators may comment, reject or retire.
- `GET /warnings/rules/{rule_id}/reviews` - review history with reviewer role and review round.

**Guides**
- `POST /guides/{id}/review` now also accepts `retire`; `approve` requires a verified professional.
- `GET /guides/{id}/reviews` - approval history (staff only).

**Assistant provenance**
- Assistant messages carry `sources` entries with `kind`: `patient_record` (patient context was actually sent) or `general_information`, followed by any real provider citations. `safety_flags` may include `verify_with_professional` when the answer touches medicines or was screened.

**Recovery insights**
- `GET /recovery/insights?days=30&patient_id=` - deterministic observations from recorded data only (pain trend, repeated symptoms, task and medicine activity, check-in gaps, insufficient-data states). Never a clinical conclusion.
