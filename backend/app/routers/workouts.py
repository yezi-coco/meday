from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_read_sync
from app.db import get_session
from app.errors import ok_response
from app.services.garmin_service import get_workout_detail, list_workouts

router = APIRouter(prefix="/api/v1/workouts", tags=["workouts"], dependencies=[Depends(require_read_sync)])


@router.get("")
async def get_workouts(
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await list_workouts(session, limit=limit, offset=offset))


@router.get("/{workout_id}/detail")
async def workout_detail(
    workout_id: int,
    force: bool = Query(default=False),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await get_workout_detail(session, workout_id, force=force))
