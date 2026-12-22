# DischargeBridge BD

**From Hospital to Home, Safely.**

DischargeBridge BD is a healthcare web application for patients and families in Bangladesh. It helps you understand the papers you leave the hospital with, follow your medicines and follow-up visits, and know when a symptom needs urgent help. The interface works in **English and Bangla**.

> DischargeBridge BD is educational support. It is not a hospital, clinic or emergency service, and it does not diagnose, treat or prescribe. In an emergency, call **999** (Bangladesh national emergency service).

## What it does

| Module | What you get |
|---|---|
| **Accounts & roles** | Patient, caregiver, professional, hospital admin and system admin accounts with server-side authorization. |
| **Patient dashboard** | Today's medicines, upcoming follow-ups, pending tasks, open warning signs and adherence at a glance. |
| **Discharge interpreter** | Upload a PDF/JPG/PNG or paste the discharge text; the document is read, structured, validated and explained - with every missing or unclear item marked instead of guessed. |
| **Medication schedule** | The prescription as documented plus a daily slot view where you record what you actually took. Prescription and adherence stay separate. |
| **Follow-ups** | Appointments with status tracking and rescheduling that keeps the history. Dates are never invented. |
| **Recovery guides** | Bilingual education library with sources and review state. |
| **Warning signs & escalation** | A deterministic (non-AI) symptom check against reviewed rules, emergency guidance that never waits for AI, and a record of events. |
| **Caregiver portal** | A patient grants a family member scoped access; every access is logged and the patient can revoke it at any time. |
| **Professional portal** | Clinicians see records from their own hospital, verify records, and can request DxGPT differential-diagnosis suggestions (unreviewed AI output, never shown to patients). |
| **Notifications** | Reminders with honest delivery status (in-app vs email). |
| **Analytics** | Personal adherence and activity, de-identified hospital measures, platform overview. |
| **Administration** | Users, hospitals, clinical review queue, audit log and settings. |
| **Recovery tracker** | Daily patient-reported check-ins: feeling, symptoms, pain, optional measurements, wound observations with photos - wired to the deterministic warning engine. |
| **Recovery timeline** | Every real event in one filterable timeline, plus milestones and an overview (task completion is labelled as such, never "recovery %"). |
| **Printable summary** | Branded A4 PDF of a record in English or Bangla, with shaped Bangla text and a source legend. |
| **AI assistant** | DxGPT-backed patient assistant with minimised context, emergency short-circuit and answer screening. |
| **Shared family care** | Patients assign care tasks to consented caregivers, who accept and complete them with a full history. |

## Architecture

```
React SPA (Vite, TypeScript, Tailwind v4)
   |  Bearer access token (memory) + HttpOnly refresh cookie
   v
FastAPI  (/api/v1, Python, Pydantic, SQLAlchemy 2)
   |-- PostgreSQL 17  (single source of truth, Alembic migrations)
   |-- Groq API      (server-side only, optional - deterministic fallback without a key)
   `-- Tesseract OCR (optional, for images - manual text entry otherwise)
```

- The browser never holds a secret: only a short-lived access token in memory and an HttpOnly refresh cookie.
- Every endpoint enforces access rules server-side. Cross-user reads return **404** (existence is hidden), staff-only actions return **403**.
- AI output is validated against a strict schema before storage and is always labelled as needing human review.

## Repository layout

```
├── backend/
│   ├── app/
│   │   ├── api/v1/          # endpoint modules (auth, discharges, medications, ...)
│   │   ├── core/           # config, database, security, errors
│   │   ├── models/         # SQLAlchemy models (25 tables)
│   │   ├── schemas/        # Pydantic request/response models
│   │   ├── services/       # authz, audit, documents, extraction pipeline, ...
│   │   ├── data/           # seed guides + warning rules (JSON)
│   │   └── prompts/        # versioned AI prompts
│   ├── alembic/            # migrations
│   ├── tests/              # pytest suite (real PostgreSQL)
│   └── seed_content.py     # idempotent guide/rule seeder
├── frontend/
│   └── src/                # pages, layouts, components, contexts, i18n
├── docs/                   # API, SECURITY, AI_SAFETY, DEPLOYMENT, ENVIRONMENT
└── .github/workflows/      # CI + GitHub Pages deployment
```

## Local development

Prerequisites: Python 3.14 + [uv](https://docs.astral.sh/uv/), Node 22+, PostgreSQL 17.

```powershell
# 1. Database
#    create the databases once (psql):
#    CREATE DATABASE dischargebridge;  CREATE DATABASE dischargebridge_test;

# 2. Environment
Copy-Item .env.example backend\.env      # edit DATABASE_URL / SECRET_KEY if needed

# 3. Backend
cd backend
uv sync
uv run python -m alembic upgrade head
uv run python seed_content.py           # optional: guides + warning rules
uv run python -m uvicorn app.main:app --reload --port 8000
# docs at http://localhost:8000/docs

# 4. Frontend (in another terminal)
cd frontend
npm install
npm run dev                            # http://localhost:5173 (proxies /api to :8000)
```

Optional OCR for image uploads: run `backend/scripts/setup_ocr.ps1` (Tesseract + Bengali/English data). Without it, image documents are reported as needing manual text instead of silently failing.

## Testing

```powershell
# Backend - 134 tests against a real PostgreSQL test database
cd backend
$env:PYTHONPATH=''    # only needed on machines with a global PYTHONPATH
uv run python -m pytest -q

# Frontend - unit tests + type-check + production build
cd frontend
npm test
npm run build
```

The backend suite expects `TEST_DATABASE_URL` (defaults to `postgresql+psycopg://postgres:postgres@localhost:5432/dischargebridge_test`). Tests never call the real Groq API; AI paths are monkeypatched.

## Configuration

All configuration is environment-driven - see [`.env.example`](.env.example) and [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md). Important:

- `SECRET_KEY` must be a strong random value in production (the app refuses to start with the placeholder when `APP_ENV=production`).
- `AI_API_KEY` is optional. Without it, interpretation uses the deterministic fallback extractor (clearly labelled in the UI, `model_used: deterministic-fallback`).
- Email (`SMTP_*`) is optional. Without it, notifications are in-app only and the API never claims an email was sent.

## Documentation

- [API Reference](docs/API.md)
- [Security](docs/SECURITY.md)
- [AI Safety](docs/AI_SAFETY.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Environment Variables](docs/ENVIRONMENT.md)
- [User Guide](docs/USER_GUIDE.md)
- [Testing](docs/TESTING.md)

## Production deployment

| Component | Service | Config in repo |
|---|---|---|
| Frontend | GitHub Pages | `.github/workflows/deploy-pages.yml` |
| Backend | Any Python host (GitHub Pages cannot run FastAPI) | backend as-is |
| Database | Supabase PostgreSQL | existing project |
| CI | GitHub Actions | `.github/workflows/ci.yml` |

Frontend URL after deployment: **https://kinh2oaaz-cyber.github.io/DischargeBridgeBD/**

The frontend needs the repository variable `VITE_API_ORIGIN` set to the public backend URL. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md).

## Known limitations

- The AI interpretation path requires a Groq API key and was **not verified end-to-end in this environment** (no key configured). The deterministic fallback path is fully tested.
- Email delivery is unconfigured, so email notifications are recorded as `not_sent` and never as delivered.
- Bengali OCR depends on Tesseract language data; PDF text layers and manual text work without it.
- Recovery guides and warning rules ship as `in_review` (no clinical sign-off yet) and say so in the UI.

## AI assistance

This project was developed with AI coding assistance (OpenCode). All AI-assisted output remains subject to human review, and the product itself never presents AI output as clinically verified.
