# AGENTS.md - DischargeBridge BD

Instructions for AI coding agents working on this repository.

## Project

**DischargeBridge BD** - a healthcare web app for hospital discharge management in Bangladesh, built for patients, caregivers, professionals, hospital administrators and system administrators. Tagline: *From Hospital to Home, Safely.*

This project is independent from any other codebase on this machine. Never modify or import from another project's directory, and never reuse its credentials.

## Stack

| Area | Technology |
|---|---|
| Frontend | React 19 + TypeScript + Vite + Tailwind CSS v4 + React Router + Lucide + Recharts |
| Backend | Python 3.14 + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic |
| Database | PostgreSQL 17 |
| AI | Groq (OpenAI-compatible), server-side only, optional |
| OCR | Tesseract (optional) |

## Commands

```powershell
# backend (from backend/)
uv run python -m alembic upgrade head
uv run python -m pytest -q
uv run python -m uvicorn app.main:app --reload --port 8000

# frontend (from frontend/)
npm test
npm run build
npm run dev
```

If the machine has a global `PYTHONPATH` pointing at another project, prefix commands with `$env:PYTHONPATH='';`.

## Architecture rules

1. Work incrementally; keep changes consistent with the existing structure.
2. All API routes live under `/api/v1` and are registered in `app/api/v1/router.py`.
3. Access control is server-side: use `app/services/authz.py` and `app/services/records.py`. Cross-user reads return **404**, role violations **403**.
4. Record patient-data access by non-owners with `record_patient_access` so the consent access log works.
5. Audit sensitive actions with `record_audit`.
6. Validate every request with Pydantic schemas (`app/schemas/`).
7. Soft-delete with `deleted_at`; never hard-delete clinical rows.
8. Never put secrets in the frontend or in the repository.
9. The AI never creates, changes or stops a medication; only humans do, with an audit trail.
10. Never invent medical information: missing/unclear data is marked, not guessed.
11. Emergency guidance is deterministic and must never depend on the AI.
12. Keep English and Bangla UI strings in `frontend/src/i18n/namespaces/` - one namespace file per module, merged automatically.

## Tests

- Backend: pytest against a real PostgreSQL database (`TEST_DATABASE_URL`). AI calls are always monkeypatched - never hit the network in tests.
- Frontend: vitest + jsdom.
- A change is not done until the relevant suite passes and `npm run build` succeeds.

## Safety

This is healthcare software. When in doubt, be conservative, preserve uncertainty and prefer a 404/403 over leaking data.
