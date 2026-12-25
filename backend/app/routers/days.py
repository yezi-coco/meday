from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_read_sync
from app.db import get_session
from app.errors import APIError, ok_response
from app.services.stats_service import list_days
from app.time_utils import parse_date_str, today_shanghai

router = APIRouter(prefix="/api/v1/days", tags=["days"], dependencies=[Depends(require_read_sync)])


@router.get("")
async def get_days(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        today = today_shanghai()
        d_from = parse_date_str(from_date, default_today=False) if from_date else today - dt.timedelta(days=13)
        d_to = parse_date_str(to_date, default_today=False) if to_date else today
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    if d_from > d_to:
        raise APIError(400, "BAD_REQUEST", "from 日期不能晚于 to 日期")
    return ok_response({"items": await list_days(session, d_from, d_to)})
