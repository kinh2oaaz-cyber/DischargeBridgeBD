"""Idempotent seed of the recovery guide library and warning rules.

Usage (from backend/):

    uv run python seed_content.py

Re-running is safe: existing slugs/codes are skipped, never duplicated or
overwritten (edit content in the database or extend the JSON with new entries).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models import (
    GuideSource,
    RecoveryGuide,
    WarningRule,
    utcnow,
)

DATA_DIR = Path(__file__).resolve().parent / "app" / "data"


def _load(name: str) -> list[dict]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def seed_guides(db: Session) -> tuple[int, int]:
    created = skipped = 0
    for item in _load("guides.json"):
        exists = db.execute(
            select(RecoveryGuide.id).where(RecoveryGuide.slug == item["slug"])
        ).scalar_one_or_none()
        if exists is not None:
            skipped += 1
            continue
        guide = RecoveryGuide(
            slug=item["slug"],
            category=item["category"],
            audience=item.get("audience", "patient"),
            title_en=item["title_en"],
            title_bn=item.get("title_bn"),
            description_en=item["description_en"],
            description_bn=item.get("description_bn"),
            content_en=item["content_en"],
            content_bn=item.get("content_bn"),
            warnings=item.get("warnings", []),
            review_status=item.get("review_status", "in_review"),
        )
        db.add(guide)
        db.flush()
        for source in item.get("sources", []):
            db.add(
                GuideSource(
                    guide_id=guide.id,
                    title=source["title"],
                    url=source.get("url"),
                    reference_text=source.get("reference_text"),
                    accessed_at=utcnow(),
                )
            )
        created += 1
    db.commit()
    return created, skipped


def seed_warning_rules(db: Session) -> tuple[int, int]:
    created = skipped = 0
    for item in _load("warning_rules.json"):
        exists = db.execute(
            select(WarningRule.id).where(WarningRule.code == item["code"])
        ).scalar_one_or_none()
        if exists is not None:
            skipped += 1
            continue
        db.add(
            WarningRule(
                code=item["code"],
                category=item.get("category", "general"),
                level=item["level"],
                title_en=item["title_en"],
                title_bn=item.get("title_bn"),
                description_en=item["description_en"],
                description_bn=item.get("description_bn"),
                action_en=item["action_en"],
                action_bn=item.get("action_bn"),
                patterns=item.get("patterns", []),
                source_reference=item.get("source_reference"),
                review_status=item.get("review_status", "in_review"),
                is_active=True,
            )
        )
        created += 1
    db.commit()
    return created, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guides-only", action="store_true")
    parser.add_argument("--rules-only", action="store_true")
    args = parser.parse_args()

    with SessionLocal() as db:
        if not args.rules_only:
            made, skipped = seed_guides(db)
            print(f"Guides: {made} inserted, {skipped} already present")
        if not args.guides_only:
            made, skipped = seed_warning_rules(db)
            print(f"Warning rules: {made} inserted, {skipped} already present")


if __name__ == "__main__":
    main()
