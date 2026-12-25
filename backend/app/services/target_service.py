from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import APIError
from app.models.profile import TargetSchedule, UserProfile
from app.schemas.api import ProfileUpdateRequest
from app.time_utils import parse_date_str, today_shanghai


async def get_or_create_profile(session: AsyncSession) -> UserProfile:
    profile = await session.get(UserProfile, 1)
    if profile is None:
        profile = UserProfile(id=1)
        session.add(profile)
        await session.flush()
    return profile


async def list_schedules(session: AsyncSession) -> list[TargetSchedule]:
    stmt = select(TargetSchedule).order_by(TargetSchedule.effective_date.asc())
    return list((await session.execute(stmt)).scalars().all())


def effective_target_for_date(
    profile: UserProfile,
    schedules: list[TargetSchedule],
    target_date: dt.date,
) -> dict:
    chosen: TargetSchedule | None = None
    for s in schedules:
        if s.effective_date <= target_date:
            chosen = s
        else:
            break
    if chosen is not None:
        return {
            "kcal": round(float(chosen.daily_target_kcal), 2),
            "carb_g": round(float(chosen.carb_target_g), 2),
            "protein_g": round(float(chosen.protein_target_g), 2),
            "fat_g": round(float(chosen.fat_target_g), 2),
            "effective_date": chosen.effective_date.isoformat(),
            "source": "schedule",
        }
    return {
        "kcal": round(float(profile.daily_target_kcal), 2),
        "carb_g": round(float(profile.carb_target_g), 2),
        "protein_g": round(float(profile.protein_target_g), 2),
        "fat_g": round(float(profile.fat_target_g), 2),
        "effective_date": None,
        "source": "base",
    }


async def get_profile_snapshot(session: AsyncSession) -> dict:
    profile = await get_or_create_profile(session)
    schedules = await list_schedules(session)
    today = today_shanghai()
    upcoming = [
        {
            "id": s.id,
            "effective_date": s.effective_date.isoformat(),
            "kcal": round(float(s.daily_target_kcal), 2),
            "carb_g": round(float(s.carb_target_g), 2),
            "protein_g": round(float(s.protein_target_g), 2),
            "fat_g": round(float(s.fat_target_g), 2),
            "note": s.note,
        }
        for s in schedules
        if s.effective_date > today
    ]
    return {
        "base": {
            "kcal": round(float(profile.daily_target_kcal), 2),
            "carb_g": round(float(profile.carb_target_g), 2),
            "protein_g": round(float(profile.protein_target_g), 2),
            "fat_g": round(float(profile.fat_target_g), 2),
        },
        "today_effective": effective_target_for_date(profile, schedules, today),
        "height_cm": round(float(profile.height_cm), 2),
        "target_weight_kg": round(float(profile.target_weight_kg), 2),
        "scheduled": upcoming[0] if upcoming else None,
        "schedules": [
            {
                "id": s.id,
                "effective_date": s.effective_date.isoformat(),
                "kcal": round(float(s.daily_target_kcal), 2),
                "carb_g": round(float(s.carb_target_g), 2),
                "protein_g": round(float(s.protein_target_g), 2),
                "fat_g": round(float(s.fat_target_g), 2),
                "note": s.note,
            }
            for s in schedules
        ],
    }


async def update_profile_targets(session: AsyncSession, payload: ProfileUpdateRequest) -> dict:
    profile = await get_or_create_profile(session)

    if payload.height_cm is not None:
        profile.height_cm = payload.height_cm
    if payload.target_weight_kg is not None:
        profile.target_weight_kg = payload.target_weight_kg

    has_macro_update = any(
        v is not None for v in (payload.kcal, payload.carb_g, payload.protein_g, payload.fat_g)
    )
    if payload.effective_date:
        if not has_macro_update:
            raise APIError(400, "BAD_REQUEST", "指定 effective_date 时至少需提供 kcal/carb_g/protein_g/fat_g 之一")
        try:
            eff_date = parse_date_str(payload.effective_date, default_today=False)
        except ValueError as exc:
            raise APIError(400, "BAD_REQUEST", str(exc)) from exc

        existing = (
            await session.execute(select(TargetSchedule).where(TargetSchedule.effective_date == eff_date))
        ).scalar_one_or_none()
        new_kcal = payload.kcal if payload.kcal is not None else float(profile.daily_target_kcal)
        new_carb = payload.carb_g if payload.carb_g is not None else float(profile.carb_target_g)
        new_prot = payload.protein_g if payload.protein_g is not None else float(profile.protein_target_g)
        new_fat = payload.fat_g if payload.fat_g is not None else float(profile.fat_target_g)

        if existing is None:
            session.add(
                TargetSchedule(
                    effective_date=eff_date,
                    daily_target_kcal=new_kcal,
                    carb_target_g=new_carb,
                    protein_target_g=new_prot,
                    fat_target_g=new_fat,
                    note=payload.note,
                )
            )
        else:
            existing.daily_target_kcal = new_kcal
            existing.carb_target_g = new_carb
            existing.protein_target_g = new_prot
            existing.fat_target_g = new_fat
            if payload.note:
                existing.note = payload.note
    else:
        if payload.kcal is not None:
            profile.daily_target_kcal = payload.kcal
        if payload.carb_g is not None:
            profile.carb_target_g = payload.carb_g
        if payload.protein_g is not None:
            profile.protein_target_g = payload.protein_g
        if payload.fat_g is not None:
            profile.fat_target_g = payload.fat_g

    await session.commit()
    return await get_profile_snapshot(session)
