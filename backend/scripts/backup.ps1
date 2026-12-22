# Creates a PostgreSQL backup of DischargeBridge BD.
#
#   .\scripts\backup.ps1
#   .\scripts\backup.ps1 -ConnectionUri "postgresql://user:pass@localhost:5432/dischargebridge" -OutputDir "D:\backups"
#
# By default it reads DATABASE_URL from the environment (.env is not parsed
# here - export it first: $env:DATABASE_URL = ...). Passwords are never stored.

param(
    [string]$ConnectionUri = $env:DATABASE_URL,
    [string]$OutputDir = "./backups"
)

$ErrorActionPreference = "Stop"

if (-not $ConnectionUri) {
    throw "No database URL. Set DATABASE_URL or pass -ConnectionUri (postgresql://user:pass@host:5432/db)."
}

# SQLAlchemy URLs look like postgresql+psycopg://... - pg_dump wants postgresql://...
$uri = $ConnectionUri -replace '^postgresql\+[a-z0-9]+://', 'postgresql://'

$pgDump = (Get-Command pg_dump -ErrorAction SilentlyContinue).Source
if (-not $pgDump -and (Test-Path "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe")) {
    $pgDump = "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"
}
if (-not $pgDump) {
    throw "pg_dump not found. Install the PostgreSQL client tools or add them to PATH."
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$file = Join-Path $OutputDir "dischargebridge-$stamp.dump"

& $pgDump --format=custom --no-owner --file=$file --dbname=$uri
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed (exit $LASTEXITCODE)."
}

Write-Host "Backup written: $file"
Write-Host "Restore with: .\scripts\restore.ps1 -File `"$file`""
