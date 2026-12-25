from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_rw, require_read_sync
from app.db import get_session
from app.errors import ok_response
from app.schemas.api import ProfileUpdateRequest
from app.services.target_service import get_profile_snapshot, update_profile_targets

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


@router.get("", dependencies=[Depends(require_read_sync)])
async def get_profile(session: AsyncSession = Depends(get_session)) -> dict:
    return ok_response(await get_profile_snapshot(session))


@router.patch("", dependencies=[Depends(require_admin_rw)])
async def patch_profile(
    payload: ProfileUpdateRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await update_profile_targets(session, payload))
