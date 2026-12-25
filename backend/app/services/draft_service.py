from __future__ import annotations

import datetime as dt
import secrets

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import APIError
from app.models.draft import MealDraft
from app.models.metrics import DailyLog
from app.schemas.api import DraftEntryInput, DraftPatchItem, LibraryUpsertRequest
from app.services.library_service import (
    load_all_library_items,
    normalize_food_name,
    upsert_library_item,
)
from app.services.meal_service import (
    list_meals,
    refresh_daily_intake,
    resolve_food_input,
    write_resolved_meal,
)
from app.services.nutrition_calc import (
    calc_food_from_per100,
    calc_food_from_totals,
    kj_to_kcal,
    meal_default_time,
    meal_type_code,
    meal_type_label,
    parse_meal_type,
)
from app.services.target_service import effective_target_for_date, get_or_create_profile, list_schedules
from app.time_utils import ensure_aware_shanghai, now_shanghai, parse_date_str, parse_time_str, today_shanghai


def _summarize_draft_meals(expanded_meals: list[dict]) -> tuple[list[dict], list[str]]:
    summaries: list[dict] = []
    unmatched: list[str] = []
    seen_unmatched: set[str] = set()

    for m in expanded_meals:
        matched_foods = [f for f in m["foods"] if f["matched"]]
        kcal = round(sum(float(f["kcal"]) for f in matched_foods), 2)
        carb_g = round(sum(float(f["carb_kcal"]) for f in matched_foods) / 4.0, 2)
        prot_g = round(sum(float(f["protein_kcal"]) for f in matched_foods) / 4.0, 2)
        fat_g = round(sum(float(f["fat_kcal"]) for f in matched_foods) / 9.0, 2)
        meal_unmatched = []
        for f in m["foods"]:
            if not f["matched"]:
                meal_unmatched.append(f["raw_name"])
                key = normalize_food_name(f["raw_name"])
                if key not in seen_unmatched:
                    seen_unmatched.add(key)
                    unmatched.append(f["raw_name"])
        summaries.append(
            {
                "date": m["date"],
                "type": meal_type_code(m["type_code"]),
                "label": meal_type_label(m["type_code"]),
                "kcal": kcal,
                "carb_g": carb_g,
                "protein_g": prot_g,
                "fat_g": fat_g,
                "foods": m["foods"],
                "unmatched": meal_unmatched,
            }
        )
    return summaries, unmatched


async def _today_budget(session: AsyncSession) -> dict:
    today = today_shanghai()
    profile = await get_or_create_profile(session)
    schedules = await list_schedules(session)
    target = effective_target_for_date(profile, schedules, today)["kcal"]
    log = await session.get(DailyLog, today)
    intake = round(float(log.intake_kcal), 2) if log else 0.0
    return {
        "date": today.isoformat(),
        "intake_kcal": intake,
        "target_kcal": target,
        "remaining_kcal": round(target - intake, 2),
        "percent": round((intake / target * 100.0), 1) if target > 0 else 0.0,
    }


async def _commit_expanded_meals(
    session: AsyncSession,
    expanded_meals: list[dict],
    pending_lib_items: list[dict],
) -> dict:
    # Upsert pending library items atomically inside commit so abandoned drafts never pollute library.
    saved_lib_names: list[str] = []
    for raw_lib in pending_lib_items:
        req = LibraryUpsertRequest(**raw_lib)
        item = await upsert_library_item(session, req)
        saved_lib_names.append(item.name)

    affected_dates: set[dt.date] = set()
    written_meals: list[dict] = []
    for m in expanded_meals:
        m_date = dt.date.fromisoformat(m["date"])
        m_type = int(m["type_code"])
        m_time = parse_time_str(m.get("time"), meal_default_time(m_type))
        mode = m.get("mode") or "append"
        resolved = [
            {
                "name": f["name"],
                "grams": f["grams"],
                "kcal": f["kcal"],
                "carb_kcal": f["carb_kcal"],
                "protein_kcal": f["protein_kcal"],
                "fat_kcal": f["fat_kcal"],
            }
            for f in m["foods"]
        ]
        await write_resolved_meal(session, m_date, m_type, resolved, mode=mode, meal_time=m_time)
        affected_dates.add(m_date)
        written_meals.append(
            {
                "date": m["date"],
                "type": meal_type_code(m_type),
                "label": meal_type_label(m_type),
                "kcal": round(sum(float(f["kcal"]) for f in resolved), 2),
                "food_count": len(resolved),
            }
        )

    await refresh_daily_intake(session, affected_dates)
    result: dict = {
        "committed_meals": len(written_meals),
        "affected_dates": sorted(d.isoformat() for d in affected_dates),
        "saved_to_library": saved_lib_names,
        "meals": written_meals,
    }
    if today_shanghai() in affected_dates:
        result["today_budget"] = await _today_budget(session)
    return result


async def preview_meals(
    session: AsyncSession,
    entries: list[DraftEntryInput],
    *,
    commit_if_matched: bool = False,
) -> dict:
    library_items = await load_all_library_items(session)
    expanded_meals: list[dict] = []

    for entry in entries:
        m_type = parse_meal_type(entry.type)
        m_time = parse_time_str(entry.time, meal_default_time(m_type)).strftime("%H:%M")
        resolved_foods: list[dict] = []
        for fi in entry.foods:
            res, src = resolve_food_input(fi, library_items)
            if res is not None:
                resolved_foods.append(
                    {
                        "raw_name": fi.name.strip(),
                        "name": res["name"],
                        "matched": True,
                        "source": src,
                        "grams": res["grams"],
                        "kcal": res["kcal"],
                        "carb_kcal": res["carb_kcal"],
                        "protein_kcal": res["protein_kcal"],
                        "fat_kcal": res["fat_kcal"],
                        "carb_g": round(res["carb_kcal"] / 4.0, 2),
                        "protein_g": round(res["protein_kcal"] / 4.0, 2),
                        "fat_g": round(res["fat_kcal"] / 9.0, 2),
                    }
                )
            else:
                resolved_foods.append(
                    {
                        "raw_name": fi.name.strip(),
                        "name": fi.name.strip(),
                        "matched": False,
                        "source": "unmatched",
                        "grams": round(fi.grams, 2),
                        "kcal": 0.0,
                        "carb_kcal": 0.0,
                        "protein_kcal": 0.0,
                        "fat_kcal": 0.0,
                        "carb_g": 0.0,
                        "protein_g": 0.0,
                        "fat_g": 0.0,
                    }
                )

        seen_dates: set[dt.date] = set()
        for raw_d in entry.dates:
            try:
                d = parse_date_str(raw_d, default_today=False)
            except ValueError as exc:
                raise APIError(400, "BAD_REQUEST", str(exc)) from exc
            if d in seen_dates:
                continue
            seen_dates.add(d)
            expanded_meals.append(
                {
                    "date": d.isoformat(),
                    "type_code": m_type,
                    "time": m_time,
                    "mode": entry.mode,
                    "foods": [dict(f) for f in resolved_foods],
                }
            )

    summaries, unmatched = _summarize_draft_meals(expanded_meals)
    all_matched = len(unmatched) == 0

    # Auto-commit only for single meal when every food matched library/rules/explicit values
    if commit_if_matched and all_matched and len(expanded_meals) == 1:
        commit_info = await _commit_expanded_meals(session, expanded_meals, [])
        await session.commit()
        return {
            "committed": True,
            "draft_id": None,
            "all_matched": True,
            "unmatched": [],
            "meals": summaries,
            "commit": commit_info,
        }

    settings = get_settings()
    now = now_shanghai()
    expires_at = now + dt.timedelta(minutes=settings.draft_ttl_minutes)
    draft_id = f"d_{secrets.token_hex(3)}"
    while await session.get(MealDraft, draft_id) is not None:
        draft_id = f"d_{secrets.token_hex(3)}"

    draft = MealDraft(
        id=draft_id,
        payload_json={"meals": expanded_meals, "pending_library_items": []},
        unmatched_json=unmatched,
        all_matched=all_matched,
        expires_at=expires_at,
    )
    session.add(draft)
    await session.commit()

    return {
        "committed": False,
        "draft_id": draft_id,
        "all_matched": all_matched,
        "unmatched": unmatched,
        "expires_at": expires_at.isoformat(),
        "meals": summaries,
    }


def _load_valid_draft(draft: MealDraft | None, draft_id: str) -> MealDraft:
    if draft is None:
        raise APIError(404, "NOT_FOUND", f"草稿不存在: {draft_id}")
    if draft.committed_at is not None:
        raise APIError(409, "DRAFT_ALREADY_COMMITTED", f"草稿已提交过: {draft_id}")
    exp = ensure_aware_shanghai(draft.expires_at)
    if exp is not None and exp < now_shanghai():
        raise APIError(410, "DRAFT_EXPIRED", f"草稿已过期，请重新 preview: {draft_id}")
    return draft


def _apply_patch_to_food(food: dict, patch: DraftPatchItem) -> None:
    grams = float(food["grams"])
    if patch.total_kcal is not None:
        calc = calc_food_from_totals(grams, patch.total_kcal, patch.total_carb, patch.total_protein, patch.total_fat)
        src = "patched_total"
    elif patch.kcal is not None or patch.energy_kj is not None:
        kcal_100 = patch.kcal if patch.kcal is not None else kj_to_kcal(patch.energy_kj or 0.0)
        calc = calc_food_from_per100(grams, kcal_100, patch.carb or 0.0, patch.protein or 0.0, patch.fat or 0.0)
        src = "patched_per100"
    else:
        raise APIError(400, "BAD_REQUEST", f"补录项 {patch.name} 必须提供 kcal、energy_kj 或 total_kcal")

    food["name"] = (patch.canonical_name or patch.name).strip()
    food["matched"] = True
    food["source"] = src
    food["kcal"] = calc["kcal"]
    food["carb_kcal"] = calc["carb_kcal"]
    food["protein_kcal"] = calc["protein_kcal"]
    food["fat_kcal"] = calc["fat_kcal"]
    food["carb_g"] = round(calc["carb_kcal"] / 4.0, 2)
    food["protein_g"] = round(calc["protein_kcal"] / 4.0, 2)
    food["fat_g"] = round(calc["fat_kcal"] / 9.0, 2)


async def patch_draft(
    session: AsyncSession,
    draft_id: str,
    items: list[DraftPatchItem],
    *,
    save_to_library: bool = False,
) -> dict:
    draft = _load_valid_draft(await session.get(MealDraft, draft_id), draft_id)
    payload = dict(draft.payload_json)
    expanded_meals = [
        {**m, "foods": [dict(f) for f in m["foods"]]}
        for m in payload.get("meals", [])
    ]
    pending_lib = list(payload.get("pending_library_items", []))
    applied: list[str] = []

    for patch in items:
        target_key = normalize_food_name(patch.name)
        hit = False
        for m in expanded_meals:
            for f in m["foods"]:
                if normalize_food_name(f["raw_name"]) == target_key or normalize_food_name(f["name"]) == target_key:
                    _apply_patch_to_food(f, patch)
                    hit = True
        if not hit:
            raise APIError(404, "NOT_FOUND", f"草稿 {draft_id} 中未找到食物项: {patch.name}")
        applied.append(patch.name)

        should_save = save_to_library or patch.save_to_library
        if should_save and (patch.kcal is not None or patch.energy_kj is not None):
            kcal_100 = patch.kcal if patch.kcal is not None else kj_to_kcal(patch.energy_kj or 0.0)
            lib_name = (patch.canonical_name or patch.name).strip()
            pending_lib = [x for x in pending_lib if x["name"] != lib_name]
            pending_lib.append(
                {
                    "name": lib_name,
                    "alias": patch.alias,
                    "kcal": kcal_100,
                    "carb": patch.carb or 0.0,
                    "protein": patch.protein or 0.0,
                    "fat": patch.fat or 0.0,
                    "serving": patch.serving,
                    "category": patch.category,
                    "note": patch.note,
                }
            )

    summaries, unmatched = _summarize_draft_meals(expanded_meals)
    draft.payload_json = {"meals": expanded_meals, "pending_library_items": pending_lib}
    draft.unmatched_json = unmatched
    draft.all_matched = len(unmatched) == 0
    await session.commit()

    return {
        "draft_id": draft_id,
        "patched": applied,
        "all_matched": draft.all_matched,
        "unmatched": unmatched,
        "pending_library_count": len(pending_lib),
        "meals": summaries,
    }


async def commit_draft(session: AsyncSession, draft_id: str) -> dict:
    draft = _load_valid_draft(await session.get(MealDraft, draft_id), draft_id)
    unmatched = list(draft.unmatched_json or [])
    if unmatched:
        raise APIError(
            400,
            "DRAFT_HAS_UNMATCHED",
            f"草稿仍有未命中食物: {', '.join(unmatched)}，请先调用 PATCH /api/v1/meals/drafts/{draft_id} 补录营养值",
        )

    payload = dict(draft.payload_json)
    expanded_meals = payload.get("meals", [])
    pending_lib = payload.get("pending_library_items", [])
    result = await _commit_expanded_meals(session, expanded_meals, pending_lib)
    draft.committed_at = now_shanghai()
    await session.commit()
    return {"draft_id": draft_id, "committed": True, **result}


async def cleanup_expired_drafts(session: AsyncSession) -> int:
    stmt = delete(MealDraft).where(
        MealDraft.committed_at.is_(None),
        MealDraft.expires_at < now_shanghai(),
    )
    res = await session.execute(stmt)
    await session.commit()
    return int(res.rowcount or 0)
