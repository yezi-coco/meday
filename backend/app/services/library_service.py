from __future__ import annotations

import re
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import APIError
from app.models.food import FoodLibraryItem
from app.schemas.api import LibraryUpsertRequest
from app.services.nutrition_calc import kj_to_kcal

_NORM_RE = re.compile(r"[\s\-_（）()·•,，]+")


def normalize_food_name(text: str) -> str:
    return _NORM_RE.sub("", (text or "").strip().lower())


def serialize_library_item(item: FoodLibraryItem) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "alias": item.alias,
        "kcal": round(float(item.kcal), 2),
        "carb": round(float(item.carb), 2),
        "protein": round(float(item.protein), 2),
        "fat": round(float(item.fat), 2),
        "serving": round(float(item.serving), 2),
        "category": item.category,
        "note": item.note,
    }


def _split_aliases(alias_str: str) -> list[str]:
    return [a.strip() for a in re.split(r"[,，;/]", alias_str or "") if a.strip()]


def match_food_in_library(
    items: list[FoodLibraryItem],
    query: str,
) -> tuple[FoodLibraryItem | None, str]:
    """Return (matched_item, match_kind) using exact name -> exact alias -> fuzzy match."""
    q_norm = normalize_food_name(query)
    if not q_norm:
        return None, "none"

    # 1) Exact normalized name
    for item in items:
        if normalize_food_name(item.name) == q_norm:
            return item, "exact_name"

    # 2) Exact normalized alias
    for item in items:
        for al in _split_aliases(item.alias):
            if normalize_food_name(al) == q_norm:
                return item, "exact_alias"

    # 3) High-precision fuzzy match (substring for len>=2 or SequenceMatcher>=0.72)
    best_item: FoodLibraryItem | None = None
    best_score = 0.0
    for item in items:
        candidates = [item.name] + _split_aliases(item.alias)
        for cand in candidates:
            c_norm = normalize_food_name(cand)
            if not c_norm:
                continue
            score = SequenceMatcher(None, q_norm, c_norm).ratio()
            if len(q_norm) >= 2 and len(c_norm) >= 2 and (q_norm in c_norm or c_norm in q_norm):
                overlap = min(len(q_norm), len(c_norm)) / max(len(q_norm), len(c_norm))
                score = max(score, 0.72 + 0.25 * overlap)
            if score > best_score:
                best_score = score
                best_item = item

    if best_item is not None and best_score >= 0.72:
        return best_item, f"fuzzy({best_score:.2f})"
    return None, "none"


async def load_all_library_items(session: AsyncSession) -> list[FoodLibraryItem]:
    stmt = select(FoodLibraryItem).order_by(FoodLibraryItem.category.asc(), FoodLibraryItem.name.asc())
    return list((await session.execute(stmt)).scalars().all())


async def list_library(
    session: AsyncSession,
    q: str | None = None,
    category: str | None = None,
) -> list[dict]:
    items = await load_all_library_items(session)
    if category and category.strip() and category.strip() != "全部":
        cat = category.strip()
        items = [i for i in items if i.category == cat]
    if q and q.strip():
        q_norm = normalize_food_name(q)
        filtered: list[tuple[float, FoodLibraryItem]] = []
        for item in items:
            haystack = [item.name] + _split_aliases(item.alias)
            matched = False
            score = 0.0
            for h in haystack:
                hn = normalize_food_name(h)
                if q_norm in hn or hn in q_norm:
                    matched = True
                    score = max(score, 0.9 + 0.1 * (len(q_norm) / max(len(hn), 1)))
                else:
                    r = SequenceMatcher(None, q_norm, hn).ratio()
                    if r >= 0.55:
                        matched = True
                        score = max(score, r)
            if matched:
                filtered.append((score, item))
        filtered.sort(key=lambda pair: (-pair[0], pair[1].name))
        items = [pair[1] for pair in filtered]
    return [serialize_library_item(i) for i in items]


async def upsert_library_item(session: AsyncSession, payload: LibraryUpsertRequest) -> FoodLibraryItem:
    name = payload.name.strip()
    if payload.kcal is not None:
        kcal_val = payload.kcal
    elif payload.energy_kj is not None:
        kcal_val = kj_to_kcal(payload.energy_kj)
    else:
        raise APIError(400, "BAD_REQUEST", "请提供 kcal 或 energy_kj")

    existing = (
        await session.execute(select(FoodLibraryItem).where(FoodLibraryItem.name == name))
    ).scalar_one_or_none()
    if existing is None:
        item = FoodLibraryItem(
            name=name,
            alias=payload.alias.strip(),
            kcal=round(kcal_val, 2),
            carb=round(payload.carb, 2),
            protein=round(payload.protein, 2),
            fat=round(payload.fat, 2),
            serving=round(payload.serving, 2),
            category=payload.category.strip() or "其他",
            note=payload.note.strip(),
        )
        session.add(item)
        await session.flush()
        return item

    if payload.alias:
        existing.alias = payload.alias.strip()
    existing.kcal = round(kcal_val, 2)
    existing.carb = round(payload.carb, 2)
    existing.protein = round(payload.protein, 2)
    existing.fat = round(payload.fat, 2)
    existing.serving = round(payload.serving, 2)
    if payload.category:
        existing.category = payload.category.strip()
    if payload.note:
        existing.note = payload.note.strip()
    await session.flush()
    return existing


async def delete_library_item(session: AsyncSession, item_id: int) -> None:
    item = await session.get(FoodLibraryItem, item_id)
    if item is None:
        raise APIError(404, "NOT_FOUND", f"食物库条目不存在: {item_id}")
    await session.delete(item)
    await session.commit()
