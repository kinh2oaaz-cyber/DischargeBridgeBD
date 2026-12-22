# Environment Variables

Full descriptions: [ENVIRONMENT.md](ENVIRONMENT.md). Template: [`.env.example`](../.env.example). Only placeholders belong in the repository - never real values.

## Frontend (GitHub Pages) - public, visible in the browser bundle

| Variable | Example | Purpose |
|---|---|---|
| `VITE_API_ORIGIN` | `https://dischargebridge-api.onrender.com` | Backend origin (empty locally, where Vite proxies `/api`). |
| `VITE_BASE_PATH` | `/` | Only for sub-path hosting (GitHub Pages alternative). |

Never put a secret in a `VITE_*` variable.

## Backend (any Python host) - secret values set in the host's dashboard

| Variable | Production value |
|---|---|
| `APP_ENV` | `production` (enables HSTS, Secure cookies and the SECRET_KEY guard) |
| `SECRET_KEY` | long random secret - the app refuses to start with the placeholder in production |
| `DATABASE_URL` | `postgresql+psycopg://postgres.<ref>:<password>@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require` |
| `ALLOWED_ORIGINS` | `https://<your-app>.vercel.app` (exact origin, no wildcard) |
| `DXGPT_API_BASE_URL` | `https://dxgpt-apim.azure-api.net` |
| `DXGPT_API_KEY` | your DxGPT subscription key |
| `AI_API_BASE_URL` / `AI_MODEL` / `AI_API_KEY` | optional OpenAI-compatible provider for document interpretation |
| `DOCUMENT_STORAGE_PATH` | persistent disk path, e.g. `/var/data/documents` |
| `SMTP_*`, `NOTIFICATION_EMAIL_FROM` | optional email |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | optional overrides |
| `AUTH_RATE_LIMIT_PER_MINUTE`, `API_RATE_LIMIT_PER_MINUTE`, `AI_RATE_LIMIT_PER_MINUTE` | optional overrides |

## Where each value lives

| Environment | Location |
|---|---|
| Local development | `backend/.env` (git-ignored), `frontend/.env.local` (git-ignored) |
| Automated tests | set in `backend/tests/conftest.py`; uses the local `TEST_DATABASE_URL` |
| Production frontend | GitHub repository variable VITE_API_ORIGIN (Settings -> Variables -> Actions) |
| Production backend | Host dashboard (Render/Railway/Fly/VPS) → Environment |
| CI | GitHub Actions workflow `env:` blocks (only non-secret test values) |

## GitHub Actions secrets (only if needed)

The current CI uses no secrets: it runs against an ephemeral PostgreSQL service. If deployment workflows are added, use repository secrets (`VERCEL_TOKEN`, `RENDER_API_KEY`) - never commit them.
