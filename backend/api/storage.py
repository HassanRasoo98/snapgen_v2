"""GET /api/storage — current usage and quota for the logged-in user."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from models import User
from services import auth as auth_service
from services import storage as storage_service

router = APIRouter()


@router.get("/storage")
def get_storage(
    user: User = Depends(auth_service.require_user),
) -> dict:
    s = storage_service.stats_for_user(user)
    return {
        "used_bytes": s.used_bytes,
        "total_bytes": s.total_bytes,
        "percent": s.percent,
        "soft_warned": s.soft_warned,
        "hard_warned": s.hard_warned,
    }
