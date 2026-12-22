"""Add the Gemini settings to the Render service environment (one-off dev tool).

Merges into the existing variables and triggers a deploy. Never prints values.
"""

from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SERVICE = "srv-dcl3imqfngtc73a00rlg"

env: dict[str, str] = {}
for line in (ROOT / "backend" / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()

headers = {"Authorization": f"Bearer {env['RENDER_API_KEY']}", "Accept": "application/json"}
base = f"https://api.render.com/v1/services/{SERVICE}"

current = httpx.get(f"{base}/env-vars?limit=50", headers=headers, timeout=30).json()
variables = [
    {"key": item["envVar"]["key"], "value": item["envVar"]["value"]} for item in current
]
existing = {item["key"] for item in variables}

added = []
for key in ("GEMINI_API_KEY", "GEMINI_MODEL"):
    if env.get(key):
        variables = [item for item in variables if item["key"] != key]
        variables.append({"key": key, "value": env[key]})
        added.append(key)

response = httpx.put(f"{base}/env-vars", headers=headers, json=variables, timeout=60)
print("env update:", response.status_code, "| keys set:", ", ".join(added))

deploy = httpx.post(
    f"{base}/deploys", headers=headers, json={"clearCache": "do_not_clear"}, timeout=60
)
print("deploy trigger:", deploy.status_code)
