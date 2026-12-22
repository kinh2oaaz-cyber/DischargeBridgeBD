# Production Verification

**Date:** 2026-12-22 · **Status:** Vercel deployment pending (GitHub Pages alternative is live).

The frontend is configured for Vercel (frontend/vercel.json); the Vercel account must be connected by the owner. A public backend host is still required for the API. Those credentials are not available in this environment, so live checks below are marked as pending instead of being claimed.

## What was verified locally

| Check | Result |
|---|---|
| Backend health and readiness (`/api/v1/health`, `/health/ready`) against Supabase | Verified - `{"database":"connected"}` |
| Frontend production build (`npm run build`) | Verified |
| SPA routing in dev server (deep links) | Verified by Playwright journeys |
| PWA assets present (`manifest.webmanifest`, `sw.js`, icon) | Verified in `frontend/public` |
| Service worker does not cache API responses | Verified by code review (`/api/` is explicitly excluded) |
| Auth, records, Today, medicines, recovery, assistant, QR card | Verified by the automated suites and 4 browser journeys |
| Secrets are not in the repository | Verified by a scanner over every file to be committed (0 hits) |
| Supabase RLS blocks anon reads | Verified live (PostgREST returned no rows) |

## Pending (requires the deployed environment)

| Check | How to verify after deployment |
|---|---|
| Frontend URL loads | Open `https://<app>.vercel.app` |
| Backend URL reachable | `curl https://<api>/api/v1/health/ready` |
| CORS between them | Sign in from the Vercel URL - the browser must not block the API |
| Cross-origin refresh cookie | Sign in, reload, stay signed in (requires `ALLOWED_ORIGINS` to be exact and HTTPS) |
| Direct URL refresh | Open `/app/recovery` directly |
| PWA install prompt | Chrome DevTools → Application → Manifest (production build only) |
| Live patient workflow | Synthetic account: sign up, add a record, interpret, confirm, check in |
| Cross-patient access | Attempt with a second synthetic account - expect 404 |
| Revoked QR token | Generate, revoke, open the old link - expect "not available" |

## Deployment smoke test script (run after deploy)

```powershell
$api = "https://<backend-host>"
Invoke-RestMethod "$api/api/v1/health/ready"
# then in the browser: sign up a synthetic patient, open Today, add a record,
# run the interpretation, record a check-in, open the emergency card.
```
