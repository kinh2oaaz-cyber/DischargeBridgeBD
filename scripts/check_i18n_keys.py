"""Dev check: every t('key') used in the frontend exists in the dictionaries."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
tick = chr(96)
src = ROOT / "frontend" / "src"

keys: set[str] = set()
for path in src.rglob("*.tsx"):
    if ".test." in path.name:
        continue
    text = path.read_text(encoding="utf-8")
    keys.update(re.findall(r"(?<![\w.$])t\('([^']+)'", text))
    for raw in re.findall("(?<![\\w.$])t\\(" + tick + "([^" + tick + "]+)" + tick, text):
        if "${" in raw:
            keys.add(raw.split("${")[0])
        else:
            keys.add(raw)

defined: set[str] = set()
for path in (src / "i18n" / "namespaces").glob("*.ts"):
    text = path.read_text(encoding="utf-8")
    defined.update(re.findall(r"^\s*'([^']+)':", text, re.M))

static = [k for k in keys if not k.endswith(".")]
dynamic = sorted(k for k in keys if k.endswith("."))

print("static keys used:", len(static))
print("missing static keys:", sorted(k for k in static if k not in defined))
print("dynamic prefixes:", dynamic)
for prefix in dynamic:
    print(" ", prefix, "->", len([d for d in defined if d.startswith(prefix)]), "entries")
