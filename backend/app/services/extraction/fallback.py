"""Deterministic fallback extractor.

Used when no AI provider is configured (or the AI output cannot be validated).
It reads realistic discharge text with regex/heuristics, never invents values,
and reports lower confidence plus an explicit list of what it could not find.
"""

from __future__ import annotations

import re
from datetime import date

from app.schemas.extraction import (
    ExtractedFollowUpItem,
    ExtractedInstructionItem,
    ExtractedInvestigationItem,
    ExtractedMedicationItem,
    ExtractedWarningSignItem,
    ExtractionContent,
)

_FORM_RE = re.compile(
    r"\b(tab|tablet|cap|capsule|syp|syrup|inj|injection|susp|suspension|drops?|oint|ointment|"
    r"supp|suppository|inhaler|cream|gel|lotion)\.?\s+([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z][A-Za-z0-9\-]*){0,3})",
    re.IGNORECASE,
)
_DOSAGE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|ml|gm|mcg|iu|units?|%)\b", re.IGNORECASE)
_FREQUENCY_RES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b\d\s*\+\s*\d\s*\+\s*\d\b"), "dose pattern"),
    (re.compile(r"\b\d\s*-\s*\d\s*-\s*\d\b"), "dose pattern"),
    (re.compile(r"\b(bd|bid|b\.d\.)\b", re.I), "twice daily"),
    (re.compile(r"\b(tds|tid|t\.d\.s\.)\b", re.I), "three times daily"),
    (re.compile(r"\b(qid|q\.i\.d\.)\b", re.I), "four times daily"),
    (re.compile(r"\b(od|o\.d\.)\b", re.I), "once daily"),
    (re.compile(r"\b(hs|h\.s\.)\b", re.I), "at night"),
    (re.compile(r"\b(sos|s\.o\.s\.)\b", re.I), "if needed"),
    (re.compile(r"\b(once|twice|thrice|[a-z]+ times?)\s+(a|per)\s+day\b", re.I), "daily frequency"),
    (re.compile(r"every\s+\d+\s+hours?", re.I), "interval"),
    (re.compile(r"before (meal|food)|after (meal|food)", re.I), "meal timing"),
    (re.compile(r"\b\d+\s*(?:times?)\s*(?:daily|a day)\b", re.I), "daily frequency"),
]
_DURATION_RE = re.compile(r"(?:for|x|×)\s*(\d+)\s*(days?|weeks?|months?)", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_RELATIVE_RE = re.compile(r"after\s+(\d+)\s*(day|days|week|weeks|month|months)", re.IGNORECASE)

_TEST_WORDS = re.compile(
    r"\b(cbc|hb|haemoglobin|hemoglobin|creatinine|x-?ray|usg|ecg|echo|hba1c|blood sugar|"
    r"urine|hbsag|bilirubin|platelet|s\. |serum|mri|ct scan|ultrasound)\b",
    re.IGNORECASE,
)
_WARNING_WORDS = re.compile(
    r"(return (to|if)|come back if|if you (notice|have|develop)|seek (medical|immediate)|"
    r"warning|danger|emergency|bleeding|breathless|ফিরে আসুন|বিপদ|জরুরি)",
    re.IGNORECASE,
)
_INSTRUCTION_START = re.compile(
    r"^(avoid|rest|take|keep|do not|don'?t|continue|drink|eat|walk|apply|wash|monitor|check|"
    r"attend|follow|maintain|stop|no |plenty)",
    re.IGNORECASE,
)
_HEADING = re.compile(
    r"^(advice|instructions?|follow[\s-]?up|investigations?|medications?|medicines?|warning signs?|"
    r"discharge advice|diet|activity)\b[:\s]*$",
    re.IGNORECASE,
)


def _explicit_date(text: str) -> tuple[str | None, str | None]:
    """Return (iso_date, ambiguous_note). Only explicit dates are accepted."""
    match = _ISO_DATE_RE.search(text)
    if match:
        raw = match.group(0)
        try:
            return date.fromisoformat(raw).isoformat(), None
        except ValueError:
            return None, f"invalid date '{raw}'"
    match = _DMY_RE.search(text)
    if match:
        day, month, year = (int(part) for part in match.groups())
        if day > 12:
            try:
                return date(year, month, day).isoformat(), None
            except ValueError:
                return None, f"invalid date '{match.group(0)}'"
        return None, f"ambiguous date '{match.group(0)}' (day/month order unclear)"
    relative = _RELATIVE_RE.search(text)
    if relative:
        return None, f"relative date '{relative.group(0)}' - no calendar date was written"
    return None, None


def _frequency_in(line: str) -> str | None:
    for pattern, _label in _FREQUENCY_RES:
        match = pattern.search(line)
        if match:
            return match.group(0)
    return None


def _drug_name(form_match: re.Match, line: str) -> str:
    raw = form_match.group(2).strip()
    # Cut the name where dosage or frequency starts ("Amoxicillin 500mg 1+0+1").
    cut = len(raw)
    for match in (_DOSAGE_RE.search(raw), _ISO_DATE_RE.search(raw)):
        if match:
            cut = min(cut, match.start())
    freq = _frequency_in(raw)
    if freq:
        cut = min(cut, raw.lower().find(freq.lower()))
    name = raw[:cut].strip(" .,-")
    return name or raw.split()[0]


def _medication_from_line(line: str) -> ExtractedMedicationItem | None:
    form = _FORM_RE.search(line)
    dosage_match = _DOSAGE_RE.search(line)
    frequency = _frequency_in(line)
    if form is None and not (dosage_match and frequency):
        return None
    name = _drug_name(form, line) if form else line.split()[0].strip(".,")
    if not name or len(name) < 2:
        return None
    duration_match = _DURATION_RE.search(line)
    conditions = []
    lowered = line.lower()
    for phrase in ("before meal", "after meal", "before food", "after food", "at night", "if needed"):
        if phrase in lowered:
            conditions.append(phrase)
    confidence = 0.55
    if dosage_match:
        confidence += 0.1
    if frequency:
        confidence += 0.1
    if duration_match:
        confidence += 0.05
    return ExtractedMedicationItem(
        name=name[:200],
        dosage=dosage_match.group(0) if dosage_match else None,
        frequency=frequency,
        duration=duration_match.group(0) if duration_match else None,
        instructions=", ".join(conditions) or None,
        confidence=round(min(confidence, 0.85), 2),
        source_span=line.strip()[:500],
    )


def extract(text: str) -> ExtractionContent:
    """Deterministically read a discharge text into structured content."""
    content = ExtractionContent()
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    section = ""
    seen_meds: set[str] = set()
    for line in lines:
        heading = _HEADING.match(line)
        if heading:
            section = heading.group(1).lower()
            continue

        lowered = line.lower()

        if not content.patient_name:
            match = re.search(r"(?:patient\s*name|name)\s*[:\-]\s*(.+)", line, re.IGNORECASE)
            if match and "hospital" not in match.group(1).lower():
                content.patient_name = match.group(1).strip()[:200]
        if not content.hospital_name and "hospital" in lowered:
            match = re.search(r"([A-Z][A-Za-z.\s]+Hospital[A-Za-z\s]*)", line)
            if match:
                content.hospital_name = match.group(1).strip()[:255]
        if not content.discharge_date:
            if "discharge" in lowered and "date" in lowered:
                iso, _note = _explicit_date(line)
                if iso:
                    content.discharge_date = iso
        if not content.diagnosis:
            match = re.search(r"(?:diagnosis|dx|impression)\s*[:\-]\s*(.+)", line, re.IGNORECASE)
            if match:
                content.diagnosis = match.group(1).strip()

        medication = _medication_from_line(line)
        if medication is not None and medication.name.lower() not in seen_meds:
            seen_meds.add(medication.name.lower())
            content.medications.append(medication)
            continue

        if re.search(r"follow[\s-]?up|review|next visit|appointment|come back", lowered):
            iso, note = _explicit_date(line)
            doctor = re.search(r"(?:dr\.?|doctor)\s+([A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,2})", line)
            hospital = re.search(r"([A-Z][A-Za-z.\s]+Hospital)", line)
            content.follow_ups.append(
                ExtractedFollowUpItem(
                    date=iso,
                    hospital=hospital.group(1).strip() if hospital else None,
                    doctor=doctor.group(1).strip() if doctor else None,
                    purpose=line[:500],
                    confidence=0.7 if iso else 0.5,
                )
            )
            if note:
                # Stored on purpose text; the pipeline lifts it into ambiguous_fields.
                content.follow_ups[-1].purpose = f"{line[:400]} [{note}]"
            continue

        if _WARNING_WORDS.search(line) and (section.startswith("warning") or re.search(r"(return|if you|seek|emergency|bleeding|breath)", lowered)):
            content.warning_signs.append(
                ExtractedWarningSignItem(text=line[:500], confidence=0.6)
            )
            continue

        if section.startswith("investigation") or _TEST_WORDS.search(line):
            if len(line) <= 200 and not _INSTRUCTION_START.match(line):
                content.investigations.append(
                    ExtractedInvestigationItem(name=line[:200], confidence=0.6)
                )
                continue

        if section.startswith(("advice", "instruction")) or _INSTRUCTION_START.match(line):
            content.instructions.append(
                ExtractedInstructionItem(text=line[:1000], confidence=0.6)
            )
            continue

        if not content.diagnosis and section.startswith("diagnos"):
            content.diagnosis = line

    return content


def explain(content: ExtractionContent) -> str:
    """A factual, deterministic English explanation (no medical claims added)."""
    parts: list[str] = []
    if content.diagnosis:
        parts.append(f"Your discharge summary mentions: {content.diagnosis}.")
    if content.medications:
        lines = [f"- {m.name}" + (f" ({m.dosage})" if m.dosage else "") + (f" - {m.frequency}" if m.frequency else "") for m in content.medications]
        parts.append(f"Medicines written on it ({len(lines)}):\n" + "\n".join(lines))
    if content.follow_ups:
        parts.append(f"Follow-up visits mentioned: {len(content.follow_ups)}.")
    if content.instructions:
        parts.append(f"Care instructions written on it: {len(content.instructions)}.")
    if content.warning_signs:
        parts.append(
            "The document lists warning signs - if any of them happen, contact your hospital or emergency service."
        )
    parts.append(
        "This summary is generated from the document text only. It does not add information that was not written, "
        "and it is educational support - not official medical instructions. Always follow your doctor's advice."
    )
    return "\n\n".join(parts)
