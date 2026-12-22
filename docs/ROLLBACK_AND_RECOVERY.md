# Rollback and Recovery

Two separate things can be rolled back - and they are not the same operation.

## 1. Application rollback (code only)

| Layer | How |
|---|---|
| Frontend (Vercel) | Deployments → pick the last healthy deployment → **Promote / Instant Rollback**. No rebuild needed. |
| Backend (Render) | Manual Deploy → *Deploy previous commit*, or revert the commit on `main` (Render auto-deploys the new head). |
| GitHub | `git revert <sha>` and push; never force-push `main`. |

Rolling back code does **not** undo database migrations. If the new code depends on a new column and you roll back, the old code still works (migrations are additive), but data written by the new code may be unreadable by the old code.

## 2. Database migration rollback (review separately)

Migrations are incremental and reversible, but reverting can destroy data written after the upgrade.

```powershell
cd backend
# 1. Inspect what would be reverted
uv run python -m alembic history --current --verbose
# 2. Back up first (always)
$env:DATABASE_URL = "<production connection string>"
.\scripts\backup.ps1
# 3. Only after review + explicit approval:
uv run python -m alembic downgrade -1
```

**Do not downgrade the production database without an approved change request.** A downgrade drops columns and can lose data.

## 3. Backups

- `backend/scripts/backup.ps1` - `pg_dump` custom-format backup into `BACKUP_DIR` (reads `DATABASE_URL`, never stores credentials).
- `backend/scripts/restore.ps1` - `pg_restore --clean --if-exists`, asks for confirmation unless `-Force`.
- Supabase also keeps its own snapshots/PITR depending on the plan - check the dashboard before relying on it.
- Test a restore into a scratch database at least once before you need it.

## 4. Recovery procedure for an incident

1. Declare what is broken (frontend, backend, database, or data).
2. Prefer application rollback first - it is fast and safe.
3. If data was corrupted, restore from the most recent backup into a **new** database, verify, then switch `DATABASE_URL`.
4. Re-run the smoke tests (`/api/v1/health/ready`, sign in, open a record).
5. Write down what happened, when, and what was restored.

## 5. Smoke tests after any rollback

```powershell
curl https://<backend-host>/api/v1/health/ready
```
Expect `{"status":"ready","database":"connected",...}`. Then sign in, open **Today**, open a record, and open the emergency card.
