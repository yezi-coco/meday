from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_rw, require_read_sync
from app.db import get_session
from app.errors import APIError, ok_response
from app.schemas.api import FoodDeleteRequest, FoodUpdateRequest, MealCreateRequest, MealDeleteRequest
from app.services.meal_service import add_meal, delete_food, delete_meal, list_meals, update_food
from app.services.nutrition_calc import parse_meal_type
from app.time_utils import parse_date_str

router = APIRouter(prefix="/api/v1", tags=["meals"])


@router.get("/meals", dependencies=[Depends(require_read_sync)])
async def get_meals(
    date: str | None = Query(default=None),
    type: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        m_date = parse_date_str(date)
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    m_type = parse_meal_type(type) if type else None
    return ok_response({"date": m_date.isoformat(), "meals": await list_meals(session, m_date, m_type)})


@router.post("/meals", dependencies=[Depends(require_admin_rw)])
async def create_meal(
    payload: MealCreateRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await add_meal(session, payload))


@router.delete("/meals", dependencies=[Depends(require_admin_rw)])
async def remove_meal(
    payload: MealDeleteRequest = Body(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(
        await delete_meal(session, meal_id=payload.meal_id, date_str=payload.date, type_str=payload.type)
    )


@router.patch("/foods/{food_id}", dependencies=[Depends(require_admin_rw)])
async def patch_food_by_id(
    food_id: int,
    payload: FoodUpdateRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await update_food(session, food_id, payload))


@router.patch("/foods", dependencies=[Depends(require_admin_rw)])
async def patch_food_by_selector(
    payload: FoodUpdateRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await update_food(session, None, payload))


@router.delete("/foods/{food_id}", dependencies=[Depends(require_admin_rw)])
async def remove_food_by_id(
    food_id: int,
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await delete_food(session, food_id))


@router.delete("/foods", dependencies=[Depends(require_admin_rw)])
async def remove_food_by_selector(
    payload: FoodDeleteRequest = Body(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(
        await delete_food(session, None, date_str=payload.date, type_str=payload.type, name=payload.name)
    )
