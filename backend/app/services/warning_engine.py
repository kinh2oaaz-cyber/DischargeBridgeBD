"""Deterministic warning-sign matching.

No LLM, no network: user text is normalised and matched against reviewed
regex patterns. This is an educational check, never a diagnosis.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WarningRule

LEVEL_ORDER = {
    "info": 0,
    "contact_professional": 1,
    "urgent_medical_evaluation": 2,
    "emergency": 3,
}

DISCLAIMER = (
    "This is an educational check based on documented warning signs, not a diagnosis. "
    "If you feel this is an emergency, call 999 immediately."
)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def level_rank(level: str) -> int:
    return LEVEL_ORDER.get(level, 0)


def match_rules(text: str, rules: list[WarningRule]) -> list[WarningRule]:
    """Return rules with at least one pattern matching `text`."""
    normalized = normalize(text)
    matched: list[WarningRule] = []
    for rule in rules:
        for pattern in rule.patterns or []:
            try:
                if re.search(pattern, normalized, re.IGNORECASE | re.UNICODE):
                    matched.append(rule)
                    break
            except re.error:
                # A malformed pattern must never break the safety check.
                continue
    matched.sort(key=lambda rule: (-level_rank(rule.level), rule.code))
    return matched


def is_emergency(rules: list[WarningRule]) -> bool:
    return any(rule.level == "emergency" for rule in rules)


def evaluate_text(db: Session, text: str) -> tuple[list[WarningRule], bool]:
    """Match `text` against active rules.

    Approved rules are used when any exist. Otherwise the in-review rules run
    and the caller is told the result is unreviewed (never silently trusted).
    """
    approved = (
        db.execute(
            select(WarningRule).where(
                WarningRule.is_active.is_(True),
                WarningRule.review_status == "approved",
            )
        )
        .scalars()
        .all()
    )
    if approved:
        return match_rules(text, list(approved)), False
    in_review = (
        db.execute(
            select(WarningRule).where(
                WarningRule.is_active.is_(True),
                WarningRule.review_status == "in_review",
            )
        )
        .scalars()
        .all()
    )
    return match_rules(text, list(in_review)), bool(in_review)
