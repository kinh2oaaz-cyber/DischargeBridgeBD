# Environment Variables

The canonical list with comments is [`.env.example`](../.env.example). Copy it to `backend/.env` (backend) and use `frontend/.env.local` for frontend values.

## Frontend (Vite) - public, never secrets

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_ORIGIN` | *(empty)* | Origin of the API (e.g. `https://api.example.org`). Empty in development: Vite proxies `/api` to `localhost:8000`. |
| `VITE_BASE_PATH` | `/` | Build base path for repository deployments (`/DischargeBridge-BD/` on GitHub Pages). |

Anything prefixed `VITE_` is embedded in the public bundle. Never put a secret there.

## Backend

### Application
| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` enables HSTS, `Secure` cookies and the `SECRET_KEY` check. |
| `APP_NAME` | `DischargeBridge BD` | Service name in responses. |
| `API_PREFIX` | `/api/v1` | Mount prefix for the API router. |

### Database
| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://postgres:postgres@localhost:5432/dischargebridge` | Main database. |
| `TEST_DATABASE_URL` | `.../dischargebridge_test` | Used by pytest only. |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_RECYCLE_SECONDS` | `5` / `10` / `1800` | Connection pool tuning. |

### Security
| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | placeholder | JWT signing key. **Must be changed in production.** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access-token lifetime. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `14` | Refresh-cookie lifetime. |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | CORS allow-list (comma separated). |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `10` | Auth attempts per IP (+email) per minute. |
| `API_RATE_LIMIT_PER_MINUTE` | `120` | General requests per IP per minute. |

### Documents
| Variable | Default | Purpose |
|---|---|---|
| `DOCUMENT_STORAGE_PATH` | `./storage/documents` | Where uploaded files are stored (outside the web root). |
| `MAX_UPLOAD_MB` | `10` | Maximum upload size. |

### AI (Groq, server-side only)
| Variable | Default | Purpose |
|---|---|---|
| `AI_API_KEY` | *(empty)* | When empty, the deterministic fallback extractor is used and labelled in the UI. `GROQ_API_KEY` still works as a legacy alias. |
| `AI_MODEL` | `openai/gpt-oss-120b` | Model name. |
| `AI_API_BASE_URL` | `https://api.groq.com/openai/v1` | OpenAI-compatible base URL. |
| `AI_TIMEOUT_SECONDS` | `30` | Request timeout. |
| `AI_MAX_INPUT_CHARS` | `12000` | Document text is truncated to this before the call. |
| `AI_MAX_OUTPUT_TOKENS` | `2048` | Output cap. |
| `AI_RATE_LIMIT_PER_MINUTE` | `6` | Interpretations (and clinical support calls) per user per minute. |
| `AI_MAX_RETRIES` | `2` | Transport retries on 429/5xx. |

### DxGPT (clinical differential-diagnosis support, professionals only)
| Variable | Default | Purpose |
|---|---|---|
| `DXGPT_API_BASE_URL` | `https://dxgpt-apim.azure-api.net` | Azure API Management gateway for DxGPT. |
| `DXGPT_API_KEY` | *(empty)* | Subscription key (`Ocp-Apim-Subscription-Key`). Empty hides the feature. |
| `DXGPT_TIMEOUT_SECONDS` | `90` | How long to wait for the pushed result over Web PubSub. |

### Notifications
| Variable | Default | Purpose |
|---|---|---|
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | *(empty)* / `587` | Email delivery. Unconfigured = in-app only, never claimed as sent. |
| `NOTIFICATION_EMAIL_FROM` | *(empty)* | Sender address. |

### Other
| Variable | Default | Purpose |
|---|---|---|
| `BACKUP_DIR` | `./backups` | Where database backups are written. |
| `REMINDERS_ENABLED` | `false` | Enables the background reminder loop. |
| `REMINDER_TICK_SECONDS` | `60` | Loop interval. |
