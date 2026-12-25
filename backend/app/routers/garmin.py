from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_read_sync
from app.db import get_session
from app.errors import ok_response
from app.services.garmin_service import get_garmin_status, sync_garmin

router = APIRouter(prefix="/api/v1/garmin", tags=["garmin"], dependencies=[Depends(require_read_sync)])


@router.get("/status")
async def garmin_status(session: AsyncSession = Depends(get_session)) -> dict:
    return ok_response(await get_garmin_status(session))


@router.post("/sync")
async def garmin_sync(
    days: int | None = Query(default=None, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await sync_garmin(session, days=days, is_manual=True))
