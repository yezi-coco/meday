from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_rw, require_read_sync
from app.db import get_session
from app.errors import APIError, ok_response
from app.schemas.api import WeightUpsertRequest
from app.services.weight_service import delete_weight, list_weights, upsert_weight
from app.time_utils import parse_date_str, today_shanghai

router = APIRouter(prefix="/api/v1/weights", tags=["weights"])


@router.get("", dependencies=[Depends(require_read_sync)])
async def get_weights(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        today = today_shanghai()
        d_from = parse_date_str(from_date, default_today=False) if from_date else today - dt.timedelta(days=29)
        d_to = parse_date_str(to_date, default_today=False) if to_date else today
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    return ok_response({"items": await list_weights(session, d_from, d_to)})


@router.post("", dependencies=[Depends(require_admin_rw)])
async def record_weight(
    payload: WeightUpsertRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        w_date = parse_date_str(payload.date)
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    kg = round(payload.kg - 0.2, 2) if payload.raw_clothed else payload.kg
    if kg <= 0:
        raise APIError(400, "BAD_REQUEST", "体重数值无效")
    return ok_response(
        await upsert_weight(session, w_date, kg, payload.time, source="agent", force=payload.force)
    )


@router.delete("", dependencies=[Depends(require_admin_rw)])
async def remove_weight(
    date: str = Query(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        w_date = parse_date_str(date, default_today=False)
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    return ok_response(await delete_weight(session, w_date))
