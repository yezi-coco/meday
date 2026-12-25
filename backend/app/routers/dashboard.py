from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_read_sync
from app.db import get_session
from app.errors import APIError, ok_response
from app.services.stats_service import build_dashboard
from app.time_utils import parse_date_str

router = APIRouter(prefix="/api/v1", tags=["dashboard"], dependencies=[Depends(require_read_sync)])


@router.get("/dashboard")
async def get_dashboard(
    date: str | None = Query(default=None),
    scope: str = Query(default="week", pattern="^(week|month)$"),
    period_start: str | None = Query(default=None),
    month: str | None = Query(default=None),
    weight_days: int = Query(default=30, ge=7, le=365),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        view_date = parse_date_str(date)
        p_start = parse_date_str(period_start, default_today=False) if period_start else None
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    data = await build_dashboard(
        session,
        view_date=view_date,
        scope=scope,
        period_start=p_start,
        month=month,
        weight_days=weight_days,
    )
    return ok_response(data)
