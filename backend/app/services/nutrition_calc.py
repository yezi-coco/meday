from __future__ import annotations

import datetime as dt

from app.errors import APIError

# Canonical meal types: (int code, api string, zh label, default time)
MEAL_META: dict[int, tuple[str, str, dt.time]] = {
    0: ("breakfast", "早餐", dt.time(7, 40)),
    1: ("lunch", "午餐", dt.time(12, 30)),
    2: ("dinner", "晚餐", dt.time(18, 40)),
    3: ("afternoonTea", "下午茶", dt.time(15, 40)),
}

# Chronological display order: 早 → 午 → 下午茶 → 晚
MEAL_DISPLAY_ORDER: tuple[int, ...] = (0, 1, 3, 2)

_MEAL_TYPE_ALIASES: dict[str, int] = {
    "0": 0, "breakfast": 0, "早餐": 0, "早饭": 0, "早": 0,
    "1": 1, "lunch": 1, "午餐": 1, "午饭": 1, "中餐": 1, "午": 1,
    "2": 2, "dinner": 2, "晚餐": 2, "晚饭": 2, "晚": 2,
    "3": 3, "afternoontea": 3, "afternoon_tea": 3, "tea": 3, "snack": 3, "下午茶": 3, "加餐": 3, "茶": 3,
}

# Stable display sorting: 0 = staple/carbs, 1 = oil, 2 = sides
_STAPLE_KEYWORDS: tuple[str, ...] = (
    "米饭", "生米", "大米", "燕麦", "吐司", "红薯", "土豆", "玉米",
    "碱水面", "面条", "意面", "米线", "年糕", "贝果", "馒头", "包子",
    "三明治", "沙拉卷", "麦当劳",
)

# Fixed personal baseline rules (applied before fuzzy library lookup)
RAW_RICE_ALIASES = frozenset({"米饭（生重）", "米饭(生重)", "生米", "生大米", "大米(生重)", "大米（生重）"})
RAW_RICE_PER100 = {"name": "米饭（生重）", "kcal": 346.0, "carb": 77.9, "protein": 7.4, "fat": 0.8}

DEFAULT_OIL_ALIASES = frozenset({"油", "食用油", "烹调油", "烹饪油", "炒菜油", "牛油果油", "山姆-牛油果油", "山姆牛油果油"})
DEFAULT_OIL_PER100 = {"name": "山姆-牛油果油", "kcal": 884.0, "carb": 0.0, "protein": 0.0, "fat": 100.0}

# Garmin burn conversion: true BMR 1500 +日常 NEAT 350 + active * 0.575
GARMIN_BASE_BURN = 1850.0
GARMIN_ACTIVE_FACTOR = 0.575


def parse_meal_type(raw: str | int) -> int:
    if isinstance(raw, int) and raw in MEAL_META:
        return raw
    key = str(raw).strip().lower()
    if key in _MEAL_TYPE_ALIASES:
        return _MEAL_TYPE_ALIASES[key]
    raise APIError(400, "BAD_REQUEST", f"不支持的餐次类型: {raw}（可选 breakfast/lunch/afternoonTea/dinner）")


def meal_type_code(meal_type: int) -> str:
    return MEAL_META[meal_type][0]


def meal_type_label(meal_type: int) -> str:
    return MEAL_META[meal_type][1]


def meal_default_time(meal_type: int) -> dt.time:
    return MEAL_META[meal_type][2]


def kj_to_kcal(kj: float) -> float:
    return round(kj / 4.184, 2)


def food_priority(name: str) -> int:
    n = name.strip()
    if any(kw in n for kw in _STAPLE_KEYWORDS):
        return 0
    if "油" in n:
        return 1
    return 2


def food_sort_key(name: str, sort_order: int) -> tuple[int, int]:
    return (food_priority(name), sort_order)


def resolve_personal_rule(raw_name: str) -> dict | None:
    cleaned = raw_name.strip().replace(" ", "")
    if cleaned in RAW_RICE_ALIASES:
        return dict(RAW_RICE_PER100)
    if cleaned in DEFAULT_OIL_ALIASES:
        return dict(DEFAULT_OIL_PER100)
    return None


def calc_food_from_per100(grams: float, kcal: float, carb: float, protein: float, fat: float) -> dict:
    ratio = grams / 100.0
    carb_g = carb * ratio
    protein_g = protein * ratio
    fat_g = fat * ratio
    return {
        "grams": round(grams, 2),
        "kcal": round(kcal * ratio, 2),
        "carb_kcal": round(carb_g * 4.0, 2),
        "protein_kcal": round(protein_g * 4.0, 2),
        "fat_kcal": round(fat_g * 9.0, 2),
    }


def calc_food_from_totals(
    grams: float,
    total_kcal: float,
    total_carb: float | None = None,
    total_protein: float | None = None,
    total_fat: float | None = None,
) -> dict:
    return {
        "grams": round(grams, 2),
        "kcal": round(total_kcal, 2),
        "carb_kcal": round((total_carb or 0.0) * 4.0, 2),
        "protein_kcal": round((total_protein or 0.0) * 4.0, 2),
        "fat_kcal": round((total_fat or 0.0) * 9.0, 2),
    }


def garmin_burn_kcal(active_kcal: float) -> float:
    return round(GARMIN_BASE_BURN + max(0.0, active_kcal) * GARMIN_ACTIVE_FACTOR, 2)


def map_workout_type(type_key: str) -> int:
    k = (type_key or "").lower()
    if any(w in k for w in ("run", "jog", "treadmill", "trail")):
        return 0
    if any(w in k for w in ("strength", "weight", "gym", "fitness")):
        return 1
    if any(w in k for w in ("cycl", "bike", "spinning")):
        return 2
    if "swim" in k:
        return 3
    if any(w in k for w in ("walk", "hik")):
        return 4
    return 5


WORKOUT_TYPE_NAMES: dict[int, str] = {
    0: "running",
    1: "strength",
    2: "cycling",
    3: "swimming",
    4: "walking",
    5: "other",
}
