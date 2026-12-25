from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workout import GarminSyncState, Workout
from app.services.stats_service import calibrated_avg_burn_7d, list_days, _load_day_context
from app.services.target_service import get_profile_snapshot
from app.services.weight_service import list_weights
from app.time_utils import now_shanghai, today_shanghai


async def build_ai_context(session: AsyncSession, days: int = 14) -> dict:
    window = max(1, min(days, 90))
    today = today_shanghai()
    from_date = today - dt.timedelta(days=window - 1)

    profile = await get_profile_snapshot(session)
    day_items = await list_days(session, from_date, today)
    weights = await list_weights(session, from_date=from_date, to_date=today)
    weight_by_date = {w["date"]: w for w in weights}

    _, _, logs_by_date, _, meal_types_by_date = await _load_day_context(
        session, today - dt.timedelta(days=6), today
    )
    avg_burn_7d = calibrated_avg_burn_7d(logs_by_date, meal_types_by_date, today)

    enriched_days = []
    for item in day_items:
        w = weight_by_date.get(item["date"])
        enriched_days.append(
            {
                **item,
                "weight_kg": w["kg"] if w else None,
                "weight_ma7_kg": w["ma7_kg"] if w else None,
            }
        )

    complete_past = [
        d for d in enriched_days
        if dt.date.fromisoformat(d["date"]) < today
        and not d["is_unusable"]
        and not d["is_partial"]
        and d["intake_kcal"] > 0
    ]
    unusable_dates = [d["date"] for d in enriched_days if d["is_unusable"]]
    avg_intake = round(sum(d["intake_kcal"] for d in complete_past) / len(complete_past), 1) if complete_past else 0.0
    burn_vals = [d["burn_kcal"] for d in complete_past if d["burn_kcal"] > 0]
    avg_burn = round(sum(burn_vals) / len(burn_vals), 1) if burn_vals else avg_burn_7d
    net_vals = [d["net_kcal"] for d in complete_past if d["net_kcal"] is not None]
    total_net = round(sum(net_vals), 1) if net_vals else 0.0
    avg_net = round(total_net / len(net_vals), 1) if net_vals else 0.0

    # 7,700 kcal ≈ 1 kg fat
    est_fat_loss = round(total_net / 7700.0, 2) if net_vals else 0.0
    actual_delta = round(weights[-1]["kg"] - weights[0]["kg"], 2) if len(weights) >= 2 else None

    w_stmt = (
        select(Workout)
        .where(Workout.started_at >= dt.datetime.combine(from_date, dt.time.min, tzinfo=now_shanghai().tzinfo))
        .order_by(Workout.started_at.desc())
    )
    workouts = list((await session.execute(w_stmt)).scalars().all())
    gs = await session.get(GarminSyncState, 1)

    return {
        "generated_at": now_shanghai().isoformat(timespec="seconds"),
        "window_days": window,
        "profile": {
            "today_effective": profile["today_effective"],
            "height_cm": profile["height_cm"],
            "target_weight_kg": profile["target_weight_kg"],
            "scheduled": profile["scheduled"],
        },
        "summary": {
            "complete_days": len(complete_past),
            "unusable_days": unusable_dates,
            "avg_intake_kcal": avg_intake,
            "avg_burn_kcal": avg_burn,
            "avg_net_kcal": avg_net,
            "total_net_kcal": total_net,
            "estimated_fat_loss_kg": est_fat_loss,
            "actual_weight_delta_kg": actual_delta,
            "calibrated_avg_burn_7d": avg_burn_7d,
        },
        "days": enriched_days,
        "workouts": {
            "count": len(workouts),
            "total_kcal": round(sum(float(w.kcal) for w in workouts), 1),
            "total_duration_seconds": sum(int(w.duration_seconds) for w in workouts),
            "acwr": gs.acwr_json if gs else None,
            "items": [
                {
                    "id": w.id,
                    "title": w.title,
                    "started_at": w.started_at.isoformat(),
                    "distance_km": round(float(w.distance_km), 2),
                    "duration_seconds": int(w.duration_seconds),
                    "kcal": round(float(w.kcal), 1),
                    "avg_hr": int(w.avg_hr),
                    "training_load": round(float(w.training_load), 1),
                }
                for w in workouts
            ],
        },
    }
