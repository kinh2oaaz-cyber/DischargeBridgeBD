"""API v1 router registry.

Every feature module registers here; `main.py` mounts the whole registry
under /api/v1.
"""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    analytics,
    assistant,
    auth,
    clinical,
    consents,
    discharges,
    emergency,
    followups,
    guides,
    health,
    medications,
    notifications,
    recovery,
    scanner,
    tasks,
    today,
    users,
    warnings,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(consents.router)
api_router.include_router(discharges.router)
api_router.include_router(medications.router)
api_router.include_router(followups.router)
api_router.include_router(tasks.router)
api_router.include_router(guides.router)
api_router.include_router(warnings.router)
api_router.include_router(warnings.emergency_router)
api_router.include_router(clinical.router)
api_router.include_router(recovery.router)
api_router.include_router(today.router)
api_router.include_router(assistant.router)
api_router.include_router(scanner.router)
api_router.include_router(emergency.router)
api_router.include_router(notifications.router)
api_router.include_router(analytics.router)
api_router.include_router(admin.router)
