# Deployment

Two independently deployable pieces: the **FastAPI backend** (with PostgreSQL) and the **React frontend** (static).

## Production architecture

| Component | Service |
|---|---|
| Source code | GitHub (`kinh2oaaz-cyber/DischargeBridgeBD`) |
| Frontend | Vercel (`frontend/`, config in `frontend/vercel.json`) |
| Backend | Render (`backend/`, blueprint in `render.yaml`) |
| Database | Supabase PostgreSQL (existing project) |
| CI | GitHub Actions (`.github/workflows/ci.yml`) |

Configuration files are in the repository; the accounts themselves must be connected by the owner (see §5).

### Frontend on Vercel
1. Import the GitHub repository in Vercel, set **Root Directory** to `frontend`.
2. Environment variables: `VITE_API_ORIGIN=https://<backend-host>` (public, no secrets).
3. Build: `npm run build`, output `dist` (Vercel reads `frontend/vercel.json`).
4. SPA routing is handled by the rewrite in `vercel.json`; the service worker is served with `no-cache`.

### Backend on Render
1. Create a Blueprint from `render.yaml` (or a Web Service with root `backend`).
2. Build: `pip install uv && uv sync --frozen --no-dev`; start: `uv run python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Set the secret environment variables in the Render dashboard - `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_ORIGINS` (the exact Vercel origin), `DXGPT_API_KEY` - never in the repository.
4. Health check: `/api/v1/health`.

### Migrations
Run them explicitly from a trusted machine, never automatically on every deploy:

```powershell
cd backend
$env:DATABASE_URL = "<production Supabase URL>"
uv run python -m alembic current        # confirm the revision
uv run python -m alembic upgrade head   # after review and a backup
```

## 1. Backend (FastAPI + PostgreSQL)

### Requirements
- Python 3.14 and [uv](https://docs.astral.sh/uv/)
- PostgreSQL 17 (reachable via `DATABASE_URL`)
- Optional: Tesseract OCR for image documents, Groq API key for AI interpretation

### Steps

```powershell
cd backend
uv sync                                   # production deps from pyproject.toml / uv.lock
Copy-Item ..\.env.example .env             # then edit the values

# Required in production:
#   APP_ENV=production
#   SECRET_KEY=<long random value>          (the app refuses the placeholder)
#   DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:5432/dischargebridge
#   ALLOWED_ORIGINS=https://<your-frontend-origin>

uv run python -m alembic upgrade head
uv run python seed_content.py             # guides + warning rules (idempotent, optional)

uv run python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Put the backend behind a TLS-terminating reverse proxy (nginx, Caddy, the platform's load balancer). The app itself expects HTTPS in production so the refresh cookie is sent with `Secure`.

### Health checks
- `GET /api/v1/health` - liveness (`{status: "ok"}`)
- `GET /api/v1/health/ready` - database connectivity + whether the AI provider is configured (never exposes secrets)

### Database
- Migrations live in `backend/alembic/versions/`; run `alembic upgrade head` on every deploy.
- Backups: `pg_dump` into `BACKUP_DIR` (see `scripts/`); test a restore before you need it.

### Optional integrations
| Feature | Configuration |
|---|---|
| AI interpretation | `AI_API_KEY` (server-side only) |
| Email notifications | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `NOTIFICATION_EMAIL_FROM` |
| Image OCR | Tesseract + `backend/scripts/setup_ocr.ps1` (or the Linux equivalent and `TESSDATA_PREFIX`) |
| Reminder scheduler | `REMINDERS_ENABLED=true` + a scheduled call to `POST /api/v1/notifications/reminders/run` as an administrator |

## 2. Frontend (static)

### Build

```powershell
cd frontend
npm ci
$env:VITE_API_ORIGIN = "https://api.example.org"   # public, no secrets
$env:VITE_BASE_PATH = "/DischargeBridge-BD/"       # only for a GitHub Pages project site
npm run build                                     # -> frontend/dist
```

Serve `frontend/dist` with any static host. For client-side routing, rewrite unknown paths to `index.html` (the GitHub Pages workflow uses `404.html` for this).

### GitHub Pages (workflow included)

`.github/workflows/deploy-pages.yml` builds and deploys after CI succeeds on `main`:

1. Repository settings → Pages → Source: **GitHub Actions**.
2. Set the repository variable `VITE_API_ORIGIN` (Settings → Variables) to the public API URL.
3. Push to `main`; the site is published at `https://<owner>.github.io/<repo>/`.

## 3. CI

`.github/workflows/ci.yml` runs on every push/PR:
- backend: PostgreSQL 17 service → `uv sync --frozen` → `alembic upgrade head` → `pytest`
- frontend: `npm ci` → `npm test` → `npm run build`

## 4. Production checklist

- [ ] `SECRET_KEY` is long, random and unique; `APP_ENV=production`
- [ ] `ALLOWED_ORIGINS` lists exactly your frontend origin(s) over HTTPS
- [ ] Database credentials are restricted and not the default `postgres/postgres`
- [ ] Backups scheduled and a restore has been tested
- [ ] `DOCUMENT_STORAGE_PATH` is on disk with restrictive permissions (documents are sensitive)
- [ ] `AI_API_KEY` set if you want AI interpretation (otherwise the fallback is used and labelled)
- [ ] SMTP configured if you want email (otherwise notifications stay in-app and are marked `not_sent`)
- [ ] Admin account created and professional accounts verified through the admin API
- [ ] Warning rules and guides clinically reviewed and approved before relying on them
- [ ] Health endpoints wired into your uptime monitor
