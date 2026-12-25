from __future__ import annotations

import calendar as cal_mod
import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.meal import Meal
from app.models.metrics import DailyLog, Weight
from app.models.profile import TargetSchedule, UserProfile
from app.models.workout import GarminSyncState
from app.services.meal_service import list_meals
from app.services.target_service import effective_target_for_date, get_or_create_profile, list_schedules
from app.services.weight_service import list_weights
from app.time_utils import today_shanghai


def compute_heat_state(
    intake: float,
    target: float,
    burn: float,
    *,
    is_today: bool,
) -> str:
    """Unified 4-state color logic:
    - Today in-progress (< 50% target): keep 'good' (green) per finalized UX decision.
    - Past days (< 50% target): 'missing' (gray).
    - <= 105% target: 'good' (green).
    - > 105% target and <= calibrated/daily burn: 'warn' (amber).
    - Else: 'over' (red).
    """
    ratio = (intake / target) if target > 0 else 0.0
    if ratio < 0.50:
        return "good" if is_today else "missing"
    if ratio <= 1.05:
        return "good"
    if burn > 0 and intake <= burn:
        return "warn"
    return "over"


def is_unusable_day(d: dt.date, meal_types_present: set[int], today: dt.date) -> bool:
    """Past days missing any of breakfast(0)/lunch(1)/dinner(2) are unusable."""
    if d >= today:
        return False
    return not {0, 1, 2}.issubset(meal_types_present)


def calibrated_avg_burn_7d(
    logs_by_date: dict[dt.date, DailyLog],
    meal_types_by_date: dict[dt.date, set[int]],
    today: dt.date,
) -> float:
    """Single source of truth: mean burn_kcal over [today-6, today-1] complete non-partial days."""
    vals: list[float] = []
    for offset in range(1, 7):
        d = today - dt.timedelta(days=offset)
        log = logs_by_date.get(d)
        if log is None:
            continue
        if log.is_partial:
            continue
        intake = float(log.intake_kcal)
        burn = float(log.burn_kcal)
        if intake <= 0 or burn <= 0:
            continue
        if is_unusable_day(d, meal_types_by_date.get(d, set()), today):
            continue
        vals.append(burn)
    return round(sum(vals) / len(vals), 2) if vals else 0.0


async def _load_day_context(
    session: AsyncSession,
    from_date: dt.date,
    to_date: dt.date,
) -> tuple[
    UserProfile,
    list[TargetSchedule],
    dict[dt.date, DailyLog],
    dict[dt.date, list[Meal]],
    dict[dt.date, set[int]],
]:
    profile = await get_or_create_profile(session)
    schedules = await list_schedules(session)

    logs_stmt = select(DailyLog).where(DailyLog.log_date >= from_date, DailyLog.log_date <= to_date)
    logs = list((await session.execute(logs_stmt)).scalars().all())
    logs_by_date = {l.log_date: l for l in logs}

    meals_stmt = (
        select(Meal)
        .options(selectinload(Meal.foods))
        .where(Meal.meal_date >= from_date, Meal.meal_date <= to_date)
    )
    meals = list((await session.execute(meals_stmt)).scalars().all())
    meals_by_date: dict[dt.date, list[Meal]] = {}
    meal_types_by_date: dict[dt.date, set[int]] = {}
    for m in meals:
        meals_by_date.setdefault(m.meal_date, []).append(m)
        meal_types_by_date.setdefault(m.meal_date, set()).add(m.meal_type)
    return profile, schedules, logs_by_date, meals_by_date, meal_types_by_date


def _build_day_item(
    d: dt.date,
    today: dt.date,
    profile: UserProfile,
    schedules: list[TargetSchedule],
    logs_by_date: dict[dt.date, DailyLog],
    meals_by_date: dict[dt.date, list[Meal]],
    meal_types_by_date: dict[dt.date, set[int]],
    avg_burn_7d: float,
) -> dict:
    log = logs_by_date.get(d)
    meals = meals_by_date.get(d, [])
    present = meal_types_by_date.get(d, set())
    target_info = effective_target_for_date(profile, schedules, d)
    target = target_info["kcal"]

    intake = round(float(log.intake_kcal), 2) if (log and d <= today) else round(
        sum(float(f.kcal) for m in meals for f in m.foods), 2
    )
    burn = round(float(log.burn_kcal), 2) if (log and d <= today) else 0.0
    burn_ref = burn if burn > 0 else avg_burn_7d
    unusable = is_unusable_day(d, present, today)

    if d > today:
        heat_state = "future"
    elif intake <= 0 and d < today:
        heat_state = "missing"
    elif unusable:
        heat_state = "missing"
    else:
        heat_state = compute_heat_state(intake, target, burn_ref, is_today=(d == today))

    carb_g = round(sum(float(f.carb_kcal) for m in meals for f in m.foods) / 4.0, 2)
    prot_g = round(sum(float(f.protein_kcal) for m in meals for f in m.foods) / 4.0, 2)
    fat_g = round(sum(float(f.fat_kcal) for m in meals for f in m.foods) / 9.0, 2)

    return {
        "date": d.isoformat(),
        "intake_kcal": intake,
        "burn_kcal": burn,
        "burn_ref_kcal": burn_ref,
        "target_kcal": target,
        "net_kcal": round(intake - burn, 2) if (intake > 0 and burn > 0 and not (log and log.is_partial)) else None,
        "heat_state": heat_state,
        "is_unusable": unusable,
        "is_partial": bool(log.is_partial) if log else (d == today),
        "meal_count": len(meals),
        "meal_types": sorted(present),
        "steps": int(log.steps) if log else 0,
        "resting_hr": int(log.resting_hr) if log else 0,
        "active_kcal": round(float(log.active_kcal), 2) if log else 0.0,
        "sleep_seconds": int(log.sleep_seconds) if log else 0,
        "macros_g": {"carb": carb_g, "protein": prot_g, "fat": fat_g},
    }


async def list_days(session: AsyncSession, from_date: dt.date, to_date: dt.date) -> list[dict]:
    today = today_shanghai()
    query_from = min(from_date, today - dt.timedelta(days=6))
    query_to = max(to_date, today)
    profile, schedules, logs_by_date, meals_by_date, meal_types_by_date = await _load_day_context(
        session, query_from, query_to
    )
    avg_burn_7d = calibrated_avg_burn_7d(logs_by_date, meal_types_by_date, today)

    out: list[dict] = []
    cur = from_date
    while cur <= to_date:
        out.append(
            _build_day_item(
                cur, today, profile, schedules, logs_by_date, meals_by_date, meal_types_by_date, avg_burn_7d
            )
        )
        cur += dt.timedelta(days=1)
    return out


def _bmi_info(latest_kg: float | None, height_cm: float) -> dict:
    if not latest_kg or height_cm <= 0:
        return {"value": None, "zone": "unknown", "label": "—"}
    h_m = height_cm / 100.0
    bmi = round(latest_kg / (h_m * h_m), 1)
    if bmi < 18.5:
        return {"value": bmi, "zone": "under", "label": "偏瘦"}
    if bmi < 24.0:
        return {"value": bmi, "zone": "normal", "label": "正常"}
    if bmi < 28.0:
        return {"value": bmi, "zone": "over", "label": "偏胖"}
    return {"value": bmi, "zone": "obese", "label": "肥胖"}


def _monday_of(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


async def build_dashboard(
    session: AsyncSession,
    *,
    view_date: dt.date,
    scope: str = "week",
    period_start: dt.date | None = None,
    month: str | None = None,
    weight_days: int = 30,
) -> dict:
    today = today_shanghai()

    # Period window (week or month)
    if scope == "month":
        if month and len(month) >= 7:
            y, m = int(month[:4]), int(month[5:7])
        else:
            ref = period_start or view_date
            y, m = ref.year, ref.month
        p_start = dt.date(y, m, 1)
        last_day = cal_mod.monthrange(y, m)[1]
        p_end = dt.date(y, m, last_day)
    else:
        p_start = _monday_of(period_start or view_date)
        p_end = p_start + dt.timedelta(days=6)

    # Calendar month
    if month and len(month) >= 7:
        cy, cm = int(month[:4]), int(month[5:7])
    else:
        cy, cm = view_date.year, view_date.month
    c_start = dt.date(cy, cm, 1)
    c_end = dt.date(cy, cm, cal_mod.monthrange(cy, cm)[1])

    query_from = min(p_start, c_start, view_date, today - dt.timedelta(days=6))
    query_to = max(p_end, c_end, view_date, today)
    profile, schedules, logs_by_date, meals_by_date, meal_types_by_date = await _load_day_context(
        session, query_from, query_to
    )
    avg_burn_7d = calibrated_avg_burn_7d(logs_by_date, meal_types_by_date, today)

    # Today/viewed day summary + chronological meals
    day_summary = _build_day_item(
        view_date, today, profile, schedules, logs_by_date, meals_by_date, meal_types_by_date, avg_burn_7d
    )
    target_info = effective_target_for_date(profile, schedules, view_date)
    day_meals = await list_meals(session, view_date)

    # Period bars & KPIs
    period_items: list[dict] = []
    cur = p_start
    while cur <= p_end:
        period_items.append(
            _build_day_item(
                cur, today, profile, schedules, logs_by_date, meals_by_date, meal_types_by_date, avg_burn_7d
            )
        )
        cur += dt.timedelta(days=1)

    complete_past = [
        item for item in period_items
        if dt.date.fromisoformat(item["date"]) < today
        and not item["is_unusable"]
        and not item["is_partial"]
        and item["intake_kcal"] > 0
    ]
    avg_intake = round(sum(i["intake_kcal"] for i in complete_past) / len(complete_past), 1) if complete_past else 0.0
    burn_days = [i["burn_kcal"] for i in complete_past if i["burn_kcal"] > 0]
    avg_burn = round(sum(burn_days) / len(burn_days), 1) if burn_days else avg_burn_7d
    net_days = [i["net_kcal"] for i in complete_past if i["net_kcal"] is not None]
    total_net = round(sum(net_days), 1) if net_days else 0.0

    # Period weight delta
    w_period_rows = list(
        (
            await session.execute(
                select(Weight)
                .where(Weight.weight_date >= p_start, Weight.weight_date <= p_end)
                .order_by(Weight.weight_date.asc())
            )
        ).scalars().all()
    )
    weight_delta = (
        round(float(w_period_rows[-1].kg) - float(w_period_rows[0].kg), 2)
        if len(w_period_rows) >= 2
        else None
    )

    # Calendar month
    cal_items: list[dict] = []
    cur = c_start
    while cur <= c_end:
        cal_items.append(
            _build_day_item(
                cur, today, profile, schedules, logs_by_date, meals_by_date, meal_types_by_date, avg_burn_7d
            )
        )
        cur += dt.timedelta(days=1)
    cal_good = sum(1 for i in cal_items if i["heat_state"] == "good" and dt.date.fromisoformat(i["date"]) < today)
    cal_over = sum(1 for i in cal_items if i["heat_state"] in ("warn", "over") and dt.date.fromisoformat(i["date"]) < today)
    cal_total = cal_good + cal_over
    cal_rate = round(cal_good / cal_total * 100) if cal_total > 0 else 0

    # Weight trend series & BMI
    w_from = today - dt.timedelta(days=max(1, weight_days) - 1)
    weights = await list_weights(session, from_date=w_from, to_date=today)
    latest_kg = weights[-1]["kg"] if weights else None
    if latest_kg is None:
        last_w = (await session.execute(select(Weight).order_by(Weight.weight_date.desc()).limit(1))).scalar_one_or_none()
        if last_w is not None:
            latest_kg = round(float(last_w.kg), 2)
    target_weight = round(float(profile.target_weight_kg), 2)
    height_cm = round(float(profile.height_cm), 2)

    # Garmin sync state
    gs = await session.get(GarminSyncState, 1)
    garmin_status = {
        "user_name": gs.user_name if gs else "",
        "last_sync_at": gs.last_sync_at.isoformat() if (gs and gs.last_sync_at) else None,
        "token_status": gs.token_status if gs else "unknown",
        "last_error": gs.last_error if gs else None,
        "acwr": gs.acwr_json if gs else None,
    }

    return {
        "today": today.isoformat(),
        "viewed_date": view_date.isoformat(),
        "calibrated_avg_burn_7d": avg_burn_7d,
        "target": target_info,
        "day": day_summary,
        "meals": day_meals,
        "period": {
            "scope": scope,
            "start": p_start.isoformat(),
            "end": p_end.isoformat(),
            "avg_intake_kcal": avg_intake,
            "avg_burn_kcal": avg_burn,
            "total_net_kcal": total_net,
            "weight_delta_kg": weight_delta,
            "complete_days": len(complete_past),
            "days": period_items,
        },
        "calendar": {
            "month": f"{cy:04d}-{cm:02d}",
            "good_days": cal_good,
            "over_days": cal_over,
            "compliance_rate_pct": cal_rate,
            "days": cal_items,
        },
        "weights": {
            "latest_kg": latest_kg,
            "target_kg": target_weight,
            "remaining_kg": round(latest_kg - target_weight, 2) if latest_kg is not None else None,
            "period_delta_kg": round(weights[-1]["kg"] - weights[0]["kg"], 2) if len(weights) >= 2 else None,
            "bmi": _bmi_info(latest_kg, height_cm),
            "series": weights,
        },
        "garmin": garmin_status,
    }
