from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.errors import APIError
from app.models.food import FoodLibraryItem
from app.models.meal import Meal, MealFood
from app.models.metrics import DailyLog
from app.schemas.api import FoodInput, FoodUpdateRequest, MealCreateRequest
from app.services.library_service import load_all_library_items, match_food_in_library
from app.services.nutrition_calc import (
    MEAL_DISPLAY_ORDER,
    calc_food_from_per100,
    calc_food_from_totals,
    food_sort_key,
    kj_to_kcal,
    meal_default_time,
    meal_type_code,
    meal_type_label,
    parse_meal_type,
    resolve_personal_rule,
)
from app.services.target_service import effective_target_for_date, get_or_create_profile, list_schedules
from app.time_utils import parse_date_str, parse_time_str, today_shanghai


def serialize_food(food: MealFood) -> dict:
    carb_k = float(food.carb_kcal)
    prot_k = float(food.protein_kcal)
    fat_k = float(food.fat_kcal)
    return {
        "id": food.id,
        "meal_id": food.meal_id,
        "name": food.name,
        "grams": round(float(food.grams), 2),
        "kcal": round(float(food.kcal), 2),
        "carb_kcal": round(carb_k, 2),
        "protein_kcal": round(prot_k, 2),
        "fat_kcal": round(fat_k, 2),
        "carb_g": round(carb_k / 4.0, 2),
        "protein_g": round(prot_k / 4.0, 2),
        "fat_g": round(fat_k / 9.0, 2),
    }


def serialize_meal(meal: Meal) -> dict:
    sorted_foods = sorted(meal.foods, key=lambda f: food_sort_key(f.name, f.sort_order))
    total_kcal = sum(float(f.kcal) for f in sorted_foods)
    carb_k = sum(float(f.carb_kcal) for f in sorted_foods)
    prot_k = sum(float(f.protein_kcal) for f in sorted_foods)
    fat_k = sum(float(f.fat_kcal) for f in sorted_foods)
    macro_k = carb_k + prot_k + fat_k
    if macro_k > 0:
        c_pct = round(carb_k / macro_k * 100)
        p_pct = round(prot_k / macro_k * 100)
        f_pct = max(0, 100 - c_pct - p_pct)
    else:
        c_pct = p_pct = f_pct = 0
    return {
        "id": meal.id,
        "date": meal.meal_date.isoformat(),
        "time": meal.meal_time.strftime("%H:%M"),
        "type": meal_type_code(meal.meal_type),
        "type_code": meal.meal_type,
        "label": meal_type_label(meal.meal_type),
        "kcal": round(total_kcal, 2),
        "carb_g": round(carb_k / 4.0, 2),
        "protein_g": round(prot_k / 4.0, 2),
        "fat_g": round(fat_k / 9.0, 2),
        "macro_pct": {"carb": c_pct, "protein": p_pct, "fat": f_pct},
        "foods": [serialize_food(f) for f in sorted_foods],
    }


def resolve_food_input(food: FoodInput, library_items: list[FoodLibraryItem]) -> tuple[dict | None, str]:
    """Resolve one FoodInput using priority: explicit totals > explicit per-100g > personal rule > library."""
    # 1) Explicit absolute totals
    if food.total_kcal is not None:
        return {
            "name": food.name.strip(),
            "source": "explicit_total",
            **calc_food_from_totals(food.grams, food.total_kcal, food.total_carb, food.total_protein, food.total_fat),
        }, "explicit_total"

    # 2) Explicit per-100g nutrition (supports energy_kj conversion)
    if food.kcal is not None or food.energy_kj is not None:
        kcal_100 = food.kcal if food.kcal is not None else kj_to_kcal(food.energy_kj or 0.0)
        return {
            "name": food.name.strip(),
            "source": "explicit_per100",
            **calc_food_from_per100(
                food.grams,
                kcal_100,
                food.carb or 0.0,
                food.protein or 0.0,
                food.fat or 0.0,
            ),
        }, "explicit_per100"

    # 3) Personal fixed baseline (raw rice, default avocado oil)
    rule = resolve_personal_rule(food.name)
    if rule is not None:
        return {
            "name": rule["name"],
            "source": "personal_rule",
            **calc_food_from_per100(food.grams, rule["kcal"], rule["carb"], rule["protein"], rule["fat"]),
        }, "personal_rule"

    # 4) Library exact / alias / fuzzy lookup
    matched, kind = match_food_in_library(library_items, food.name)
    if matched is not None:
        return {
            "name": matched.name,
            "source": f"library:{kind}",
            **calc_food_from_per100(
                food.grams,
                float(matched.kcal),
                float(matched.carb),
                float(matched.protein),
                float(matched.fat),
            ),
        }, f"library:{kind}"

    return None, "unmatched"


async def refresh_daily_intake(session: AsyncSession, dates: set[dt.date] | list[dt.date]) -> None:
    """Recompute daily_logs.intake_kcal & state for dates <= today; never create future DailyLog rows."""
    today = today_shanghai()
    valid_dates = sorted({d for d in dates if d <= today})
    if not valid_dates:
        return

    profile = await get_or_create_profile(session)
    schedules = await list_schedules(session)

    for d in valid_dates:
        stmt = select(Meal).options(selectinload(Meal.foods)).where(Meal.meal_date == d)
        meals = list((await session.execute(stmt)).scalars().all())
        intake = round(sum(float(f.kcal) for m in meals for f in m.foods), 2)
        target = effective_target_for_date(profile, schedules, d)["kcal"]

        if intake <= 0:
            state = -1
        elif target > 0 and intake <= target * 1.05:
            state = 0
        else:
            state = 1

        log = await session.get(DailyLog, d)
        if log is None:
            if intake > 0:
                session.add(
                    DailyLog(
                        log_date=d,
                        intake_kcal=intake,
                        burn_kcal=0,
                        state=state,
                        source=0,
                        is_partial=(d == today),
                    )
                )
        else:
            # Preserve Garmin burn/steps/hr/sleep metrics strictly!
            log.intake_kcal = intake
            log.state = state
    await session.flush()


async def list_meals(
    session: AsyncSession,
    meal_date: dt.date,
    meal_type: int | None = None,
) -> list[dict]:
    stmt = select(Meal).options(selectinload(Meal.foods)).where(Meal.meal_date == meal_date)
    if meal_type is not None:
        stmt = stmt.where(Meal.meal_type == meal_type)
    meals = list((await session.execute(stmt)).scalars().all())
    order_idx = {mt: i for i, mt in enumerate(MEAL_DISPLAY_ORDER)}
    meals.sort(key=lambda m: (order_idx.get(m.meal_type, 99), m.id))
    return [serialize_meal(m) for m in meals]


async def write_resolved_meal(
    session: AsyncSession,
    meal_date: dt.date,
    meal_type: int,
    resolved_foods: list[dict],
    *,
    mode: str = "append",
    meal_time: dt.time | None = None,
) -> Meal:
    stmt = (
        select(Meal)
        .options(selectinload(Meal.foods))
        .where(Meal.meal_date == meal_date, Meal.meal_type == meal_type)
        .order_by(Meal.id.asc())
    )
    existing = (await session.execute(stmt)).scalars().first()
    if existing is None:
        meal = Meal(
            meal_date=meal_date,
            meal_time=meal_time or meal_default_time(meal_type),
            meal_type=meal_type,
            status=1,
        )
        session.add(meal)
        await session.flush()
        start_order = 0
    else:
        meal = existing
        if mode == "replace":
            for old_food in list(meal.foods):
                await session.delete(old_food)
            await session.flush()
            start_order = 0
        else:
            start_order = max((f.sort_order for f in meal.foods), default=-1) + 1
        if meal_time is not None:
            meal.meal_time = meal_time

    for idx, rf in enumerate(resolved_foods):
        session.add(
            MealFood(
                meal_id=meal.id,
                sort_order=start_order + idx,
                name=rf["name"],
                grams=rf["grams"],
                kcal=rf["kcal"],
                carb_kcal=rf["carb_kcal"],
                protein_kcal=rf["protein_kcal"],
                fat_kcal=rf["fat_kcal"],
            )
        )
    await session.flush()
    reloaded = (
        await session.execute(
            select(Meal).options(selectinload(Meal.foods)).where(Meal.id == meal.id)
        )
    ).scalar_one()
    return reloaded


async def add_meal(session: AsyncSession, payload: MealCreateRequest) -> dict:
    try:
        m_date = parse_date_str(payload.date)
    except ValueError as exc:
        raise APIError(400, "BAD_REQUEST", str(exc)) from exc
    m_type = parse_meal_type(payload.type)
    m_time = parse_time_str(payload.time, meal_default_time(m_type))

    library_items = await load_all_library_items(session)
    resolved: list[dict] = []
    unmatched: list[str] = []
    for fi in payload.foods:
        res, _src = resolve_food_input(fi, library_items)
        if res is None:
            unmatched.append(fi.name)
        else:
            resolved.append(res)

    if unmatched:
        raise APIError(
            400,
            "FOOD_NOT_FOUND",
            f"以下食物未命中食物库且未提供营养值: {', '.join(unmatched)}。请先使用 /api/v1/meals/preview 或显式传入 kcal/carb/protein/fat",
        )

    meal = await write_resolved_meal(
        session, m_date, m_type, resolved, mode=payload.mode, meal_time=m_time
    )
    await refresh_daily_intake(session, [m_date])
    meal_id = meal.id
    await session.commit()
    refreshed = (
        await session.execute(
            select(Meal).options(selectinload(Meal.foods)).where(Meal.id == meal_id)
        )
    ).scalar_one()
    return serialize_meal(refreshed)


async def delete_meal(
    session: AsyncSession,
    *,
    meal_id: int | None = None,
    date_str: str | None = None,
    type_str: str | None = None,
) -> dict:
    affected: list[dt.date] = []
    deleted = 0
    if meal_id is not None:
        meal = await session.get(Meal, meal_id)
        if meal is None:
            raise APIError(404, "NOT_FOUND", f"餐次不存在: {meal_id}")
        affected.append(meal.meal_date)
        await session.delete(meal)
        deleted = 1
    elif date_str and type_str:
        m_date = parse_date_str(date_str)
        m_type = parse_meal_type(type_str)
        stmt = (
        select(Meal)
        .options(selectinload(Meal.foods))
        .where(Meal.meal_date == m_date, Meal.meal_type == m_type)
    )
        meals = list((await session.execute(stmt)).scalars().all())
        if not meals:
            raise APIError(404, "NOT_FOUND", f"{m_date.isoformat()} {meal_type_label(m_type)} 不存在")
        for m in meals:
            await session.delete(m)
            deleted += 1
        affected.append(m_date)
    else:
        raise APIError(400, "BAD_REQUEST", "请提供 meal_id 或 date + type")

    await session.flush()
    await refresh_daily_intake(session, affected)
    await session.commit()
    return {"deleted_meals": deleted, "affected_dates": [d.isoformat() for d in affected]}


async def _find_food_by_selector(
    session: AsyncSession,
    date_str: str,
    type_str: str,
    name: str,
) -> MealFood:
    m_date = parse_date_str(date_str)
    m_type = parse_meal_type(type_str)
    stmt = (
        select(Meal)
        .options(selectinload(Meal.foods))
        .where(Meal.meal_date == m_date, Meal.meal_type == m_type)
    )
    meals = list((await session.execute(stmt)).scalars().all())
    hits = [f for m in meals for f in m.foods if f.name == name.strip()]
    if not hits:
        hits = [f for m in meals for f in m.foods if name.strip() in f.name]
    if not hits:
        raise APIError(404, "NOT_FOUND", f"未找到食物: {name}")
    if len(hits) > 1:
        raise APIError(409, "AMBIGUOUS_MATCH", f"匹配到多条食物: {[h.name for h in hits]}，请使用 food_id 操作")
    return hits[0]


async def update_food(
    session: AsyncSession,
    food_id: int | None,
    payload: FoodUpdateRequest,
) -> dict:
    if food_id is not None:
        food = await session.get(MealFood, food_id)
        if food is None:
            raise APIError(404, "NOT_FOUND", f"食物记录不存在: {food_id}")
    elif payload.date and payload.type and payload.name:
        food = await _find_food_by_selector(session, payload.date, payload.type, payload.name)
    else:
        raise APIError(400, "BAD_REQUEST", "请提供 food_id 或 date + type + name")

    meal = await session.get(Meal, food.meal_id)
    assert meal is not None
    old_grams = float(food.grams)

    if payload.total_kcal is not None:
        grams = payload.grams if payload.grams is not None else old_grams
        calc = calc_food_from_totals(grams, payload.total_kcal, payload.total_carb, payload.total_protein, payload.total_fat)
    elif payload.kcal is not None:
        grams = payload.grams if payload.grams is not None else old_grams
        calc = calc_food_from_per100(grams, payload.kcal, payload.carb or 0.0, payload.protein or 0.0, payload.fat or 0.0)
    elif payload.grams is not None and old_grams > 0:
        scale = payload.grams / old_grams
        calc = {
            "grams": round(payload.grams, 2),
            "kcal": round(float(food.kcal) * scale, 2),
            "carb_kcal": round(float(food.carb_kcal) * scale, 2),
            "protein_kcal": round(float(food.protein_kcal) * scale, 2),
            "fat_kcal": round(float(food.fat_kcal) * scale, 2),
        }
    else:
        raise APIError(400, "BAD_REQUEST", "请提供新的 grams 或完整营养值")

    food.grams = calc["grams"]
    food.kcal = calc["kcal"]
    food.carb_kcal = calc["carb_kcal"]
    food.protein_kcal = calc["protein_kcal"]
    food.fat_kcal = calc["fat_kcal"]
    await session.flush()
    await refresh_daily_intake(session, [meal.meal_date])
    await session.commit()
    return serialize_food(food)


async def delete_food(
    session: AsyncSession,
    food_id: int | None,
    *,
    date_str: str | None = None,
    type_str: str | None = None,
    name: str | None = None,
) -> dict:
    if food_id is not None:
        food = await session.get(MealFood, food_id)
        if food is None:
            raise APIError(404, "NOT_FOUND", f"食物记录不存在: {food_id}")
    elif date_str and type_str and name:
        food = await _find_food_by_selector(session, date_str, type_str, name)
    else:
        raise APIError(400, "BAD_REQUEST", "请提供 food_id 或 date + type + name")

    meal = await session.get(Meal, food.meal_id)
    assert meal is not None
    m_date = meal.meal_date
    deleted_name = food.name
    await session.delete(food)
    await session.flush()

    # Remove parent meal card if it became empty (expire relationship to avoid double-delete warning)
    remaining = (
        await session.execute(select(MealFood.id).where(MealFood.meal_id == meal.id).limit(1))
    ).first()
    if remaining is None:
        session.expire(meal, ["foods"])
        await session.delete(meal)
        await session.flush()

    await refresh_daily_intake(session, [m_date])
    await session.commit()
    return {"deleted_food": deleted_name, "date": m_date.isoformat()}
