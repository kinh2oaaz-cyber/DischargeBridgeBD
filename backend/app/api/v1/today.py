"""Unified Today endpoint (Stage 3, Feature 1)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import User
from app.services.audit import record_patient_access
from app.services.authz import require_patient_access
from app.services.today import build_today

router = APIRouter(tags=["today"])


@router.get("/today")
def get_today(
    request: Request,
    patient_id: uuid.UUID | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """One consolidated view of the patient's recovery day.

    Reads existing records only; actions (marking a medicine or task) use the
    existing module endpoints.
    """
    target = patient_id or user.id
    require_patient_access(db, user, target, scope="discharges")
    if user.id != target:
        record_patient_access(db, user=user, patient_user_id=target, resource="today", request=request)
        db.commit()
    return build_today(db, target)
