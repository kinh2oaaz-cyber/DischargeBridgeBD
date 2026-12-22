"""Profile and preference endpoints (Module A)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import bad_request
from app.core.security import get_current_user
from app.models import (
    ROLE_PATIENT,
    ROLE_PROFESSIONAL,
    User,
    UserPreference,
)
from app.schemas.account import (
    PatientProfileUpdate,
    PreferencesOut,
    PreferencesUpdate,
    ProfessionalProfileUpdate,
    ProfileOut,
    ProfileUpdate,
)
from app.schemas.auth import UserOut
from app.services.audit import record_audit

router = APIRouter(prefix="/users", tags=["users"])


def _get_or_create_preferences(db: Session, user: User) -> UserPreference:
    prefs = db.get(UserPreference, user.id)
    if prefs is None:
        prefs = UserPreference(user_id=user.id, notification_prefs={}, ui_prefs={})
        db.add(prefs)
        db.flush()
    return prefs


def _profile_response(user: User) -> ProfileOut:
    return ProfileOut(
        user=UserOut.model_validate(user),
        patient_profile=user.patient_profile,
        professional_profile=user.professional_profile,
    )


@router.get("/me/profile", response_model=ProfileOut)
def get_profile(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    return _profile_response(user)


@router.put("/me/profile", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    """Update the caller's own profile.

    Patients edit their demographic profile; professionals edit designation and
    department. Other roles have no editable profile.
    """
    data = payload.model_dump(exclude_unset=True)
    if user.role == ROLE_PATIENT:
        patient_fields = set(PatientProfileUpdate.model_fields)
        rejected = set(data) - patient_fields
        if rejected:
            raise bad_request(
                f"These fields cannot be updated on a patient profile: {', '.join(sorted(rejected))}",
                code="invalid_profile_fields",
            )
        profile = user.patient_profile
        if profile is None:
            from app.models import PatientProfile

            profile = PatientProfile(user_id=user.id, primary_language=user.locale)
            db.add(profile)
            db.flush()
        before = {key: getattr(profile, key) for key in data}
        for key, value in data.items():
            setattr(profile, key, value)
        record_audit(
            db,
            action="profile.update",
            user=user,
            entity_type="patient_profile",
            entity_id=profile.user_id,
            before={k: str(v) if v is not None else None for k, v in before.items()},
            after={k: str(v) if v is not None else None for k, v in data.items()},
            request=request,
        )
    elif user.role == ROLE_PROFESSIONAL:
        professional_fields = set(ProfessionalProfileUpdate.model_fields)
        rejected = set(data) - professional_fields
        if rejected:
            raise bad_request(
                f"These fields cannot be updated on a professional profile: {', '.join(sorted(rejected))}",
                code="invalid_profile_fields",
            )
        profile = user.professional_profile
        if profile is None:
            raise bad_request("No professional profile exists for this account")
        for key, value in data.items():
            setattr(profile, key, value)
        record_audit(
            db,
            action="profile.update",
            user=user,
            entity_type="professional_profile",
            entity_id=profile.user_id,
            after=data,
            request=request,
        )
    else:
        raise bad_request(
            "This account type has no editable profile",
            code="no_editable_profile",
        )

    db.commit()
    db.refresh(user)
    return _profile_response(user)


@router.get("/me/preferences", response_model=PreferencesOut)
def get_preferences(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> PreferencesOut:
    prefs = _get_or_create_preferences(db, user)
    db.commit()
    return PreferencesOut(
        notification_prefs=prefs.notification_prefs or {},
        ui_prefs=prefs.ui_prefs or {},
    )


@router.put("/me/preferences", response_model=PreferencesOut)
def update_preferences(
    payload: PreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferencesOut:
    prefs = _get_or_create_preferences(db, user)
    data = payload.model_dump(exclude_unset=True)
    if "notification_prefs" in data and data["notification_prefs"] is not None:
        prefs.notification_prefs = {**(prefs.notification_prefs or {}), **data["notification_prefs"]}
    if "ui_prefs" in data and data["ui_prefs"] is not None:
        prefs.ui_prefs = {**(prefs.ui_prefs or {}), **data["ui_prefs"]}
    db.commit()
    db.refresh(prefs)
    return PreferencesOut(notification_prefs=prefs.notification_prefs, ui_prefs=prefs.ui_prefs)
