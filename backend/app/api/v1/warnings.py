"""Warning signs and escalation endpoints (Module G).

Emergency guidance is served deterministically and immediately - it never
waits for AI. The evaluator is regex-based and labelled educational.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import conflict, forbidden, not_found
from app.core.security import enforce_rate_limit, get_current_user, get_optional_current_user
from app.models import (
    LEVEL_EMERGENCY,
    ROLE_SYSTEM_ADMIN,
    User,
    WarningEvent,
    WarningRule,
    utcnow,
)
from app.schemas.common import Page
from app.schemas.content import (
    EmergencyGuidanceOut,
    ReviewHistoryItem,
    WarningEvaluateIn,
    WarningEvaluateOut,
    WarningEventCreate,
    WarningEventOut,
    WarningEventResolveIn,
    WarningMatchOut,
    WarningRuleOut,
    WarningRuleReviewIn,
)
from app.services.audit import record_audit, record_patient_access
from app.services.authz import (
    accessible_patient_ids,
    require_patient_access,
    require_professional,
    require_staff_role,
)
from app.services.records import resolve_patient_for_write
from app.services.warning_engine import DISCLAIMER, evaluate_text, is_emergency

router = APIRouter(prefix="/warnings", tags=["warnings"])
# Root-level alias for emergency guidance (GET /api/v1/emergency-guidance).
emergency_router = APIRouter(tags=["warnings"])

_FALLBACK_GUIDANCE = EmergencyGuidanceOut(
    level=LEVEL_EMERGENCY,
    title_en="Emergency help",
    title_bn="জরুরি সহায়তা",
    body_en=(
        "If you think this is an emergency, call 999 (the Bangladesh national emergency service) "
        "right now, or go to the nearest emergency department. Do not wait for this app to respond."
    ),
    body_bn=(
        "আপনার মনে হলে এটি জরুরি অবস্থা, এখনই ৯৯৯ (বাংলাদেশের জাতীয় জরুরি সেবা) নম্বরে কল করুন "
        "অথবা নিকটতম জরুরি বিভাগে যান। অ্যাপের উত্তরের জন্য অপেক্ষা করবেন না।"
    ),
    source_reference="Pending clinical verification - Bangladesh national emergency number 999 (verified)",
)


def _emergency_guidance(db: Session) -> EmergencyGuidanceOut:
    rules = (
        db.execute(
            select(WarningRule).where(
                WarningRule.is_active.is_(True),
                WarningRule.review_status == "approved",
                WarningRule.level == LEVEL_EMERGENCY,
            )
        )
        .scalars()
        .all()
    )
    if not rules:
        return _FALLBACK_GUIDANCE
    titles_en = "; ".join(rule.title_en for rule in rules[:4])
    actions_en = " ".join(rule.action_en for rule in rules[:4] if rule.action_en)
    actions_bn = " ".join(rule.action_bn for rule in rules[:4] if rule.action_bn)
    return EmergencyGuidanceOut(
        level=LEVEL_EMERGENCY,
        title_en="Emergency warning signs",
        title_bn="জরুরি লক্ষণ",
        body_en=f"{titles_en}. {actions_en} If this is an emergency, call 999 now.",
        body_bn=actions_bn or _FALLBACK_GUIDANCE.body_bn,
        source_reference="Approved emergency-level warning rules; Bangladesh national emergency number 999 (verified)",
    )


@emergency_router.get("/emergency-guidance", response_model=EmergencyGuidanceOut)
def emergency_guidance(db: Session = Depends(get_db)) -> EmergencyGuidanceOut:
    """Public, network-free emergency guidance."""
    return _emergency_guidance(db)


@router.get("/emergency-guidance", response_model=EmergencyGuidanceOut, include_in_schema=False)
def emergency_guidance_prefixed(db: Session = Depends(get_db)) -> EmergencyGuidanceOut:
    return _emergency_guidance(db)


@router.get("/rules", response_model=list[WarningRuleOut])
def list_warning_rules(
    category: str | None = Query(default=None, max_length=80),
    include_unapproved: bool = Query(default=False),
    user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> list[WarningRuleOut]:
    """Approved, active rules only. `include_unapproved` is for administrators."""
    if include_unapproved:
        if user is None or user.role != ROLE_SYSTEM_ADMIN:
            raise forbidden("Only administrators can see unapproved rules")
        stmt = select(WarningRule).where(WarningRule.is_active.is_(True))
    else:
        stmt = select(WarningRule).where(
            WarningRule.is_active.is_(True),
            WarningRule.review_status == "approved",
        )
    if category:
        stmt = stmt.where(WarningRule.category == category)
    rows = db.execute(stmt.order_by(WarningRule.level.desc(), WarningRule.code)).scalars().all()
    return [WarningRuleOut.model_validate(row) for row in rows]


@router.post("/rules/{rule_id}/review", response_model=WarningRuleOut)
def review_warning_rule(
    rule_id: uuid.UUID,
    payload: WarningRuleReviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WarningRuleOut:
    """Move a warning rule through draft / in review / approved / retired."""
    from app.models import ROLE_PROFESSIONAL, ClinicalReview

    require_staff_role(user, ROLE_PROFESSIONAL, ROLE_SYSTEM_ADMIN)
    if user.role == ROLE_PROFESSIONAL:
        require_professional(user)
    if payload.action == "approve":
        # Only a verified professional can clinically approve a rule.
        require_professional(user)

    rule = db.get(WarningRule, rule_id)
    if rule is None:
        raise not_found("Warning rule not found")

    round_number = (
        db.execute(
            select(func.count())
            .select_from(ClinicalReview)
            .where(ClinicalReview.target_type == "warning_rule", ClinicalReview.target_id == rule.id)
        ).scalar_one()
        + 1
    )

    if payload.action == "approve":
        rule.review_status = "approved"
        rule.approved_by = user.id
        rule.approved_at = utcnow()
        review_action = "approve"
    elif payload.action == "reject":
        rule.review_status = "draft"
        review_action = "reject"
    elif payload.action == "retire":
        rule.review_status = "retired"
        review_action = "retire"
    else:
        review_action = "comment"

    db.add(
        ClinicalReview(
            reviewer_user_id=user.id,
            target_type="warning_rule",
            target_id=rule.id,
            action=review_action,
            comment=payload.comment,
            reviewer_role=user.role,
            content_version=round_number,
        )
    )
    record_audit(
        db,
        action=f"warning_rule.review.{payload.action}",
        user=user,
        entity_type="warning_rule",
        entity_id=rule.id,
        after={"review_status": rule.review_status, "reviewer_role": user.role},
        request=request,
    )
    db.commit()
    db.refresh(rule)
    return WarningRuleOut.model_validate(rule)


@router.get("/rules/{rule_id}/reviews", response_model=list[ReviewHistoryItem])
def warning_rule_review_history(
    rule_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewHistoryItem]:
    """Approval history for a warning rule (staff only)."""
    from app.models import ROLE_PROFESSIONAL, ROLE_SYSTEM_ADMIN, ClinicalReview

    require_staff_role(user, ROLE_PROFESSIONAL, ROLE_SYSTEM_ADMIN)
    rule = db.get(WarningRule, rule_id)
    if rule is None:
        raise not_found("Warning rule not found")
    rows = (
        db.execute(
            select(ClinicalReview)
            .where(ClinicalReview.target_type == "warning_rule", ClinicalReview.target_id == rule.id)
            .order_by(ClinicalReview.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [ReviewHistoryItem.model_validate(row, from_attributes=True) for row in rows]


@router.post("/evaluate", response_model=WarningEvaluateOut)
def evaluate_warnings(
    payload: WarningEvaluateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WarningEvaluateOut:
    """Deterministic educational check - no LLM, no network."""
    enforce_rate_limit(f"warn_eval:{user.id}", settings.AI_RATE_LIMIT_PER_MINUTE)

    matched, unreviewed = evaluate_text(db, payload.text)
    return WarningEvaluateOut(
        matches=[
            WarningMatchOut(
                **WarningRuleOut.model_validate(rule).model_dump(),
                reviewed=rule.review_status == "approved",
            )
            for rule in matched
        ],
        emergency=is_emergency(matched),
        unreviewed=unreviewed,
        disclaimer=DISCLAIMER,
    )


@router.get("", response_model=Page[WarningEventOut])
def list_warning_events(
    status_filter: str | None = Query(default=None, alias="status"),
    patient_id: uuid.UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[WarningEventOut]:
    stmt = select(WarningEvent)
    if patient_id is not None:
        require_patient_access(db, user, patient_id, scope="discharges")
        stmt = stmt.where(WarningEvent.patient_user_id == patient_id)
    else:
        ids = accessible_patient_ids(db, user, scope="discharges")
        if ids is not None:
            stmt = stmt.where(WarningEvent.patient_user_id.in_(ids))
    if status_filter:
        stmt = stmt.where(WarningEvent.status == status_filter)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(WarningEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[WarningEventOut](
        items=[WarningEventOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=WarningEventOut, status_code=status.HTTP_201_CREATED)
def create_warning_event(
    payload: WarningEventCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WarningEventOut:
    patient_id = resolve_patient_for_write(db, user, payload.discharge_record_id, "discharges")
    event = WarningEvent(
        patient_user_id=patient_id,
        discharge_record_id=payload.discharge_record_id,
        title=payload.title,
        description=payload.description,
        level=payload.level,
        source=payload.source,
        status="open",
        recorded_by=user.id,
    )
    db.add(event)
    db.flush()
    record_audit(
        db,
        action="warning.create",
        user=user,
        entity_type="warning_event",
        entity_id=event.id,
        after={"level": event.level, "source": event.source},
        request=request,
    )
    db.commit()
    db.refresh(event)
    return WarningEventOut.model_validate(event)


def _get_event(db: Session, user: User, event_id: uuid.UUID) -> WarningEvent:
    event = db.get(WarningEvent, event_id)
    if event is None:
        raise not_found("Warning not found")
    require_patient_access(db, user, event.patient_user_id, scope="discharges")
    return event


@router.post("/{event_id}/acknowledge", response_model=WarningEventOut)
def acknowledge_warning(
    event_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WarningEventOut:
    event = _get_event(db, user, event_id)
    if event.status == "resolved":
        raise conflict("This warning is already resolved", code="invalid_warning_state")
    if event.patient_user_id != user.id:
        record_patient_access(db, user=user, patient_user_id=event.patient_user_id, resource="warning")
    event.status = "acknowledged"
    event.acknowledged_by = user.id
    event.acknowledged_at = utcnow()
    record_audit(
        db,
        action="warning.acknowledge",
        user=user,
        entity_type="warning_event",
        entity_id=event.id,
        after={"status": event.status},
        request=request,
    )
    db.commit()
    db.refresh(event)
    return WarningEventOut.model_validate(event)


@router.post("/{event_id}/resolve", response_model=WarningEventOut)
def resolve_warning(
    event_id: uuid.UUID,
    payload: WarningEventResolveIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WarningEventOut:
    event = _get_event(db, user, event_id)
    if event.status == "resolved":
        raise conflict("This warning is already resolved", code="invalid_warning_state")
    if event.patient_user_id != user.id:
        record_patient_access(db, user=user, patient_user_id=event.patient_user_id, resource="warning")
    event.status = "resolved"
    event.resolved_by = user.id
    event.resolved_at = utcnow()
    if payload.notes:
        event.notes = payload.notes
    record_audit(
        db,
        action="warning.resolve",
        user=user,
        entity_type="warning_event",
        entity_id=event.id,
        after={"status": event.status},
        request=request,
    )
    db.commit()
    db.refresh(event)
    return WarningEventOut.model_validate(event)
