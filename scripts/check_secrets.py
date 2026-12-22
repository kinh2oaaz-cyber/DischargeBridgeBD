"""Dev check: no real secret from backend/.env appears in files to be committed.

Prints only file names, never the secret values.
"""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = "change-this-to-a-secure-random-value"
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".ttf", ".woff", ".woff2", ".pdf", ".mp4", ".ico", ".zip", ".dump"}

env_text = (ROOT / "backend" / ".env").read_text(encoding="utf-8")
secrets: list[str] = []
for line in env_text.splitlines():
    key, _, value = line.partition("=")
    value = value.strip()
    if key in {"SECRET_KEY", "AI_API_KEY", "DXGPT_API_KEY", "SUPABASE_ACCESS_TOKEN", "SUPABASE_DB_PASSWORD"}:
        if len(value) > 12 and value != PLACEHOLDER:
            secrets.append(value)
    if key == "DATABASE_URL":
        match = re.search(r"://[^:]+:([^@]+)@", value)
        if match:
            secrets.append(unquote(match.group(1)))

files = subprocess.check_output(
    ["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, text=True
).splitlines()

hits = 0
for relative in files:
    path = ROOT / relative
    if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES:
        continue
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    for secret in secrets:
        if secret in content:
            print("SECRET FOUND in", relative)
            hits += 1

print(f"secrets scanned: {len(secrets)} | files: {len(files)} | hits: {hits}")
