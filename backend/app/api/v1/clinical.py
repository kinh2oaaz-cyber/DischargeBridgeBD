"""Clinical decision-support endpoints for verified professionals.

DxGPT suggestions are decision *support*: they are never shown to patients,
never stored as a diagnosis, and always require clinician judgement.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import enforce_rate_limit, get_current_user
from app.models import User
from app.schemas.clinical import (
    DifferentialDiagnosisIn,
    DifferentialDiagnosisOut,
    DxGPTSuggestion,
)
from app.services import dxgpt
from app.services.audit import record_audit
from app.services.authz import require_professional
from app.services.records import get_record_or_404, require_record_access

router = APIRouter(prefix="/clinical", tags=["clinical"])

DISCLAIMER = (
    "AI-generated differential diagnosis suggestions for clinician review only. "
    "DxGPT is not a medical device. This is not a diagnosis and does not replace clinical judgment."
)


@router.post("/differential-diagnosis", response_model=DifferentialDiagnosisOut)
async def differential_diagnosis(
    payload: DifferentialDiagnosisIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DifferentialDiagnosisOut:
    """Ask DxGPT for differential diagnoses from a clinical description.

    Restricted to verified professionals. When a discharge record is given, the
    professional must be allowed to see it (own hospital) and the request is
    audited against it.
    """
    require_professional(user)

    if payload.record_id is not None:
        record = get_record_or_404(db, payload.record_id)
        require_record_access(db, user, record, "discharges")

    enforce_rate_limit(f"dxgpt:{user.id}", settings.AI_RATE_LIMIT_PER_MINUTE)

    try:
        result = await dxgpt.run_differential(payload.description, timezone=payload.timezone)
    except dxgpt.DxGPTUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except dxgpt.DxGPTError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    suggestions: list[DxGPTSuggestion] = []
    for raw in result.get("suggestions") or []:
        try:
            suggestions.append(DxGPTSuggestion.model_validate(raw))
        except ValidationError:
            continue  # never surface a malformed suggestion

    record_audit(
        db,
        action="clinical.differential_diagnosis",
        user=user,
        entity_type="discharge_record" if payload.record_id else None,
        entity_id=payload.record_id,
        after={"provider": result.get("provider"), "suggestions": len(suggestions)},
        request=request,
    )
    db.commit()

    return DifferentialDiagnosisOut(
        suggestions=suggestions,
        provider=result.get("provider") or "DxGPT",
        reviewed=False,
        disclaimer=DISCLAIMER,
        record_id=payload.record_id,
        generated_at=datetime.now(timezone.utc),
    )
