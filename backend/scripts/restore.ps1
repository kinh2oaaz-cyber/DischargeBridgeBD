# Restores a DischargeBridge BD database backup created by backup.ps1.
#
#   .\scripts\restore.ps1 -File .\backups\dischargebridge-20260101-120000.dump -Force
#
# WARNING: this replaces the current contents of the target database.

param(
    [Parameter(Mandatory = $true)][string]$File,
    [string]$ConnectionUri = $env:DATABASE_URL,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $File)) {
    throw "Backup file not found: $File"
}
if (-not $ConnectionUri) {
    throw "No database URL. Set DATABASE_URL or pass -ConnectionUri (postgresql://user:pass@host:5432/db)."
}

$uri = $ConnectionUri -replace '^postgresql\+[a-z0-9]+://', 'postgresql://'
$safeUri = $uri -replace '://[^:]+:[^@]+@', '://***:***@'

if (-not $Force) {
    $answer = Read-Host "This will REPLACE the data in $safeUri. Type 'yes' to continue"
    if ($answer -ne "yes") {
        Write-Host "Cancelled."
        exit 0
    }
}

$pgRestore = (Get-Command pg_restore -ErrorAction SilentlyContinue).Source
if (-not $pgRestore -and (Test-Path "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe")) {
    $pgRestore = "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe"
}
if (-not $pgRestore) {
    throw "pg_restore not found. Install the PostgreSQL client tools or add them to PATH."
}

& $pgRestore --clean --if-exists --no-owner --dbname=$uri $File
if ($LASTEXITCODE -ne 0) {
    throw "pg_restore failed (exit $LASTEXITCODE)."
}

Write-Host "Restore complete. Run 'uv run python -m alembic upgrade head' to be sure the schema is current."
