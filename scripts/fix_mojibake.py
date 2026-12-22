"""Repair double-encoded UTF-8 text (e.g. 'â€¦' instead of '…') line by line.

Whole-file re-decoding fails when a file also contains genuine non-Latin text,
so each affected line is repaired independently and only if it round-trips.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "frontend" / "src"
MARKERS = ("â€", "Ã¢", "Ã©", "Â·", "Â°", "à§", "à¦")

fixed = []
for path in list(ROOT.rglob("*.ts")) + list(ROOT.rglob("*.tsx")):
    text = path.read_text(encoding="utf-8")
    if not any(marker in text for marker in MARKERS):
        continue
    changed = False
    output = []
    for line in text.splitlines(keepends=True):
        if any(marker in line for marker in MARKERS):
            try:
                candidate = line.encode("cp1252").decode("utf-8")
                if not any(marker in candidate for marker in MARKERS):
                    output.append(candidate)
                    changed = True
                    continue
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
        output.append(line)
    if changed:
        path.write_text("".join(output), encoding="utf-8")
        fixed.append(path.name)

print("fixed:", fixed)
