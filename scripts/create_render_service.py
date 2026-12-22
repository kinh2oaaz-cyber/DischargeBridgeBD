"""Create the DischargeBridge API service on Render (one-off dev tool).

Reads secrets from backend/.env and never prints them.
"""

import json
import secrets
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / "backend" / ".env"
OWNER_ID = "tea-d5kvm7coud1c73e245e0"
REPO = "https://github.com/kinh2oaaz-cyber/DischargeBridgeBD"

env: dict[str, str] = {}
for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()

api_key = env["RENDER_API_KEY"]
secret_key = env.get("RENDER_SECRET_KEY") or secrets.token_urlsafe(48)

body = {
    "type": "web_service",
    "name": "dischargebridge-api",
    "ownerId": OWNER_ID,
    "repo": REPO,
    "branch": "main",
    "rootDir": "backend",
    "autoDeploy": "yes",
    "serviceDetails": {
        "env": "python",
        "plan": "free",
        "region": "frankfurt",
        "envSpecificDetails": {
            "buildCommand": "pip install uv && uv sync --frozen --no-dev",
            "startCommand": "uv run python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT",
            "pythonVersion": "3.14.0",
        },
    },
    "envVars": [
        {"key": "APP_ENV", "value": "production"},
        {"key": "SECRET_KEY", "value": secret_key},
        {"key": "DATABASE_URL", "value": env["DATABASE_URL"]},
        {"key": "ALLOWED_ORIGINS", "value": "https://dischargebridge-bd.vercel.app"},
        {"key": "DXGPT_API_BASE_URL", "value": "https://dxgpt-apim.azure-api.net"},
        {"key": "DXGPT_API_KEY", "value": env.get("DXGPT_API_KEY", "")},
        {"key": "PYTHON_VERSION", "value": "3.14.0"},
        {"key": "DOCUMENT_STORAGE_PATH", "value": "./storage/documents"},
    ],
}

response = httpx.post(
    "https://api.render.com/v1/services",
    headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    json=body,
    timeout=90,
)
print("status:", response.status_code)
if response.status_code >= 400:
    print(response.text[:1600])
else:
    payload = response.json()
    service = payload.get("service", payload)
    print("service id:", service.get("id"))
    details = service.get("serviceDetails") or {}
    print("service url:", details.get("url"))
    if "RENDER_SECRET_KEY=" not in ENV_PATH.read_text(encoding="utf-8"):
        with ENV_PATH.open("a", encoding="utf-8") as handle:
            handle.write(f"\nRENDER_SECRET_KEY={secret_key}\n")
    print("generated SECRET_KEY stored locally as RENDER_SECRET_KEY")
