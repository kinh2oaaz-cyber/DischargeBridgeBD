"""Recovery guide library endpoints (Module F).

Public reads only ever show `approved` and `in_review` guides - a draft or
retired guide is never published. Every content change by a clinician writes a
ClinicalReview row so approval is recorded, never inferred.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request, conflict, not_found
from app.core.security import get_current_user
from app.models import (
    ROLE_PROFESSIONAL,
    ROLE_SYSTEM_ADMIN,
    ClinicalReview,
    GuideSource,
    RecoveryGuide,
    User,
    utcnow,
)
from app.schemas.common import Page
from app.schemas.content import (
    GuideCategoryOut,
    GuideCreate,
    GuideOut,
    GuideReviewIn,
    GuideSummaryOut,
    GuideUpdate,
    ReviewHistoryItem,
)
from app.services.audit import record_audit
from app.services.authz import require_professional, require_staff_role

router = APIRouter(prefix="/guides", tags=["guides"])

_PUBLIC_STATUSES = ("approved", "in_review")
_CONTENT_FIELDS = (
    "title_en", "title_bn", "description_en", "description_bn", "content_en", "content_bn", "warnings",
)


def _require_content_editor(user: User) -> None:
    require_staff_role(user, ROLE_PROFESSIONAL, ROLE_SYSTEM_ADMIN)
    if user.role == ROLE_PROFESSIONAL:
        require_professional(user)


def _get_guide(db: Session, guide_id: uuid.UUID) -> RecoveryGuide:
    guide = db.get(RecoveryGuide, guide_id)
    if guide is None or guide.deleted_at is not None:
        raise not_found("Guide not found")
    return guide


def _set_sources(db: Session, guide: RecoveryGuide, sources) -> None:
    for existing in list(guide.sources):
        db.delete(existing)
    guide.sources = [
        GuideSource(
            title=item.title,
            url=item.url,
            reference_text=item.reference_text,
            accessed_at=utcnow(),
        )
        for item in sources
    ]


@router.get("", response_model=Page[GuideSummaryOut])
def list_guides(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=80),
    audience: str | None = Query(default=None, max_length=40),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> Page[GuideSummaryOut]:
    stmt = select(RecoveryGuide).where(
        RecoveryGuide.deleted_at.is_(None),
        RecoveryGuide.review_status.in_(_PUBLIC_STATUSES),
    )
    if category:
        stmt = stmt.where(RecoveryGuide.category == category)
    if audience:
        stmt = stmt.where(RecoveryGuide.audience == audience)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                RecoveryGuide.title_en.ilike(pattern),
                RecoveryGuide.title_bn.ilike(pattern),
                RecoveryGuide.description_en.ilike(pattern),
                RecoveryGuide.description_bn.ilike(pattern),
                RecoveryGuide.content_en.ilike(pattern),
                RecoveryGuide.content_bn.ilike(pattern),
            )
        )

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(RecoveryGuide.title_en.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[GuideSummaryOut](
        items=[GuideSummaryOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/categories", response_model=list[GuideCategoryOut])
def guide_categories(db: Session = Depends(get_db)) -> list[GuideCategoryOut]:
    rows = db.execute(
        select(RecoveryGuide.category, func.count())
        .where(
            RecoveryGuide.deleted_at.is_(None),
            RecoveryGuide.review_status.in_(_PUBLIC_STATUSES),
        )
        .group_by(RecoveryGuide.category)
        .order_by(RecoveryGuide.category.asc())
    ).all()
    return [GuideCategoryOut(category=category, count=count) for category, count in rows]


@router.get("/{slug}", response_model=GuideOut)
def get_guide(slug: str, db: Session = Depends(get_db)) -> GuideOut:
    guide = db.execute(
        select(RecoveryGuide).where(
            RecoveryGuide.slug == slug,
            RecoveryGuide.deleted_at.is_(None),
            RecoveryGuide.review_status.in_(_PUBLIC_STATUSES),
        )
    ).scalar_one_or_none()
    if guide is None:
        raise not_found("Guide not found")
    return GuideOut.model_validate(guide)


@router.post("", response_model=GuideOut, status_code=status.HTTP_201_CREATED)
def create_guide(
    payload: GuideCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GuideOut:
    _require_content_editor(user)
    existing = db.execute(
        select(RecoveryGuide.id).where(RecoveryGuide.slug == payload.slug)
    ).scalar_one_or_none()
    if existing is not None:
        raise conflict("A guide with this slug already exists", code="slug_taken")

    guide = RecoveryGuide(
        slug=payload.slug,
        category=payload.category,
        audience=payload.audience,
        title_en=payload.title_en,
        title_bn=payload.title_bn,
        description_en=payload.description_en,
        description_bn=payload.description_bn,
        content_en=payload.content_en,
        content_bn=payload.content_bn,
        warnings=payload.warnings,
        review_status="draft",
        created_by=user.id,
    )
    db.add(guide)
    db.flush()
    _set_sources(db, guide, payload.sources)
    record_audit(
        db,
        action="guide.create",
        user=user,
        entity_type="guide",
        entity_id=guide.id,
        after={"slug": guide.slug, "review_status": guide.review_status},
        request=request,
    )
    db.commit()
    db.refresh(guide)
    return GuideOut.model_validate(guide)


@router.patch("/{guide_id}", response_model=GuideOut)
def update_guide(
    guide_id: uuid.UUID,
    payload: GuideUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GuideOut:
    _require_content_editor(user)
    guide = _get_guide(db, guide_id)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise bad_request("Nothing to update")

    changes: dict[str, dict] = {}
    for key, value in data.items():
        if key == "sources":
            _set_sources(db, guide, payload.sources or [])
            continue
        if key in _CONTENT_FIELDS:
            previous = getattr(guide, key)
            if previous != value:
                changes[key] = {"before": previous, "after": value}
        setattr(guide, key, value)

    if changes:
        db.add(
            ClinicalReview(
                reviewer_user_id=user.id,
                target_type="guide",
                target_id=guide.id,
                action="correct",
                changes={"changed_fields": sorted(changes)},
            )
        )
    record_audit(
        db,
        action="guide.update",
        user=user,
        entity_type="guide",
        entity_id=guide.id,
        before={key: item["before"] for key, item in changes.items()},
        after={key: item["after"] for key, item in changes.items()},
        request=request,
    )
    db.commit()
    db.refresh(guide)
    return GuideOut.model_validate(guide)


@router.post("/{guide_id}/review", response_model=GuideOut)
def review_guide(
    guide_id: uuid.UUID,
    payload: GuideReviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GuideOut:
    _require_content_editor(user)
    if payload.action == "approve":
        # Clinical approval requires a verified professional - never an admin click.
        require_professional(user)
    guide = _get_guide(db, guide_id)
    round_number = (
        db.execute(
            select(func.count())
            .select_from(ClinicalReview)
            .where(ClinicalReview.target_type == "guide", ClinicalReview.target_id == guide.id)
        ).scalar_one()
        + 1
    )

    if payload.action == "approve":
        guide.review_status = "approved"
        guide.last_reviewed_at = utcnow()
        guide.reviewed_by = user.id
        review_action = "approve"
    elif payload.action == "reject":
        guide.review_status = "draft"
        guide.last_reviewed_at = utcnow()
        guide.reviewed_by = user.id
        review_action = "reject"
    elif payload.action == "retire":
        guide.review_status = "retired"
        review_action = "retire"
    else:
        review_action = "comment"

    db.add(
        ClinicalReview(
            reviewer_user_id=user.id,
            target_type="guide",
            target_id=guide.id,
            action=review_action,
            comment=payload.comment,
            reviewer_role=user.role,
            content_version=round_number,
        )
    )
    record_audit(
        db,
        action=f"guide.review.{payload.action}",
        user=user,
        entity_type="guide",
        entity_id=guide.id,
        after={"review_status": guide.review_status, "reviewer_role": user.role},
        request=request,
    )
    db.commit()
    db.refresh(guide)
    return GuideOut.model_validate(guide)


@router.get("/{guide_id}/reviews", response_model=list[ReviewHistoryItem])
def guide_review_history(
    guide_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewHistoryItem]:
    """Approval history for a guide (staff only)."""
    _require_content_editor(user)
    guide = _get_guide(db, guide_id)
    rows = (
        db.execute(
            select(ClinicalReview)
            .where(ClinicalReview.target_type == "guide", ClinicalReview.target_id == guide.id)
            .order_by(ClinicalReview.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [ReviewHistoryItem.model_validate(row, from_attributes=True) for row in rows]
