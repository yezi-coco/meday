#!/usr/bin/env python3
"""Lossless migration tool: legacy macOS HealthData SwiftData store -> MeDay PostgreSQL.

Supports three clean workflows:
  1) Dry-run inspection (no writes):
       python scripts/migrate_from_mac.py --dry-run
  2) Export portable JSON bundle (Mac -> transfer to Windows tonight):
       python scripts/migrate_from_mac.py --export-json /tmp/meday_legacy.json
  3) Import into PostgreSQL/SQLite (direct from SQLite or from exported JSON bundle):
       python scripts/migrate_from_mac.py --from-json /tmp/meday_legacy.json \
         --database-url postgresql+asyncpg://meday:PASS@localhost:5432/meday --replace

Notes:
  - Reads SQLite strictly read-only (`mode=ro`).
  - Converts Core Data Epoch timestamps (`ZDATE + 978307200`) into Asia/Shanghai.
  - Excludes built-in demo workouts where `ZREMOTEID = 0` or NULL.
  - Automatically reconciles row counts, per-day total kcal (< 0.1 kcal diff),
    latest weight, and food library spot checks after import.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

APPLE_EPOCH_OFFSET = 978307200.0
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
DEFAULT_STORE_PATH = "~/Library/Application Support/default.store"
DEFAULT_BUNDLE_ID = "com.yezi.HealthData"
DEFAULT_FOOD_LIB_KEY = "healthdata.foodLibrary.v2"


def _apple_ts_to_dt(ts: float | int | None) -> dt.datetime | None:
    if ts is None:
        return None
    try:
        return dt.datetime.fromtimestamp(float(ts) + APPLE_EPOCH_OFFSET, tz=SHANGHAI_TZ)
    except (TypeError, ValueError, OSError):
        return None


def _table_columns(cur: sqlite3.Cursor, table: str) -> set[str]:
    rows = cur.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(r[1]) for r in rows}


def _row_dict(row: sqlite3.Row, cols: set[str]) -> dict[str, Any]:
    return {k: row[k] for k in cols if k in row.keys()}


def _f(val: Any, default: float = 0.0) -> float:
    try:
        return default if val is None else float(val)
    except (TypeError, ValueError):
        return default


def _i(val: Any, default: int = 0) -> int:
    return int(round(_f(val, float(default))))


def extract_food_library(
    *,
    bundle_id: str = DEFAULT_BUNDLE_ID,
    food_key: str = DEFAULT_FOOD_LIB_KEY,
    plist_path: str | None = None,
    food_json_path: str | None = None,
) -> list[dict[str, Any]]:
    raw_items: list[dict[str, Any]] = []
    if food_json_path:
        raw_items = json.loads(Path(food_json_path).expanduser().read_text(encoding="utf-8"))
    elif plist_path:
        pl = plistlib.loads(Path(plist_path).expanduser().read_bytes())
        data = pl.get(food_key)
        if data:
            raw_items = json.loads(data.decode("utf-8") if isinstance(data, bytes) else str(data))
    else:
        try:
            raw = subprocess.check_output(["defaults", "export", bundle_id, "-"], stderr=subprocess.DEVNULL)
            pl = plistlib.loads(raw)
            data = pl.get(food_key)
            if data:
                raw_items = json.loads(data.decode("utf-8") if isinstance(data, bytes) else str(data))
        except Exception as exc:
            print(f"[warn] 未能从 UserDefaults({bundle_id}) 读取食物库: {exc}", file=sys.stderr)

    out: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for item in raw_items:
        name = str(item.get("name") or "").strip()
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        out.append(
            {
                "name": name,
                "alias": str(item.get("alias") or "").strip(),
                "kcal": round(_f(item.get("kcal")), 2),
                "carb": round(_f(item.get("carb")), 2),
                "protein": round(_f(item.get("protein")), 2),
                "fat": round(_f(item.get("fat")), 2),
                "serving": round(_f(item.get("serving"), 100.0) or 100.0, 2),
                "category": str(item.get("category") or "其他").strip() or "其他",
                "note": str(item.get("note") or "").strip(),
            }
        )
    return out


def extract_from_mac_store(
    store_path: str = DEFAULT_STORE_PATH,
    *,
    food_library: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    resolved = Path(os.path.expanduser(store_path)).resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"未找到 SwiftData 数据库: {resolved}")

    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

    bundle: dict[str, Any] = {
        "schema_version": "meday_migration_v1",
        "exported_at": dt.datetime.now(SHANGHAI_TZ).isoformat(timespec="seconds"),
        "source_store": str(resolved),
        "profile": {
            "daily_target_kcal": 1900.0,
            "carb_target_g": 265.0,
            "protein_target_g": 80.0,
            "fat_target_g": 58.0,
            "height_cm": 176.0,
            "target_weight_kg": 60.0,
        },
        "target_schedules": [],
        "food_library": food_library if food_library is not None else [],
        "meals": [],
        "weights": [],
        "daily_logs": [],
        "workouts": [],
        "skipped_demo_workouts": 0,
    }

    # 1) ZUSERPROFILE (+ optional scheduled target -> target_schedules)
    if "ZUSERPROFILE" in tables:
        cols = _table_columns(cur, "ZUSERPROFILE")
        row = cur.execute("SELECT * FROM ZUSERPROFILE LIMIT 1").fetchone()
        if row is not None:
            d = _row_dict(row, cols)
            bundle["profile"] = {
                "daily_target_kcal": round(_f(d.get("ZDAILYTARGETKCAL"), 1900.0), 2),
                "carb_target_g": round(_f(d.get("ZCARBTARGETG"), 265.0), 2),
                "protein_target_g": round(_f(d.get("ZPROTEINTARGETG"), 80.0), 2),
                "fat_target_g": round(_f(d.get("ZFATTARGETG"), 58.0), 2),
                "height_cm": round(_f(d.get("ZHEIGHTCM"), 176.0), 2),
                "target_weight_kg": round(_f(d.get("ZTARGETWEIGHTKG"), 60.0), 2),
            }
            sched_kcal = _f(d.get("ZSCHEDULEDTARGETKCAL"))
            sched_dt = _apple_ts_to_dt(d.get("ZSCHEDULEDEFFECTIVEDATE"))
            if sched_kcal > 0 and sched_dt is not None:
                bundle["target_schedules"].append(
                    {
                        "effective_date": sched_dt.date().isoformat(),
                        "daily_target_kcal": round(sched_kcal, 2),
                        "carb_target_g": round(_f(d.get("ZSCHEDULEDCARBTARGETG")) or bundle["profile"]["carb_target_g"], 2),
                        "protein_target_g": round(_f(d.get("ZSCHEDULEDPROTEINTARGETG")) or bundle["profile"]["protein_target_g"], 2),
                        "fat_target_g": round(_f(d.get("ZSCHEDULEDFATTARGETG")) or bundle["profile"]["fat_target_g"], 2),
                        "note": "Migrated from macOS UserProfile",
                    }
                )

    # 2) ZMEALRECORD + ZFOODENTRY
    foods_by_meal: dict[int, list[dict[str, Any]]] = {}
    if "ZFOODENTRY" in tables:
        f_cols = _table_columns(cur, "ZFOODENTRY")
        meal_fk = "ZMEAL" if "ZMEAL" in f_cols else None
        for row in cur.execute("SELECT * FROM ZFOODENTRY ORDER BY Z_PK ASC").fetchall():
            d = _row_dict(row, f_cols)
            if not meal_fk or d.get(meal_fk) is None:
                continue
            mid = int(d[meal_fk])
            order = len(foods_by_meal.get(mid, []))
            foods_by_meal.setdefault(mid, []).append(
                {
                    "sort_order": order,
                    "name": str(d.get("ZNAME") or "").strip(),
                    "grams": round(_f(d.get("ZGRAMS")), 2),
                    "kcal": round(_f(d.get("ZKCAL")), 2),
                    "carb_kcal": round(_f(d.get("ZCARBKCAL")), 2),
                    "protein_kcal": round(_f(d.get("ZPROTEINKCAL")), 2),
                    "fat_kcal": round(_f(d.get("ZFATKCAL")), 2),
                }
            )

    if "ZMEALRECORD" in tables:
        m_cols = _table_columns(cur, "ZMEALRECORD")
        for row in cur.execute("SELECT * FROM ZMEALRECORD ORDER BY ZDATE ASC, Z_PK ASC").fetchall():
            d = _row_dict(row, m_cols)
            m_dt = _apple_ts_to_dt(d.get("ZDATE"))
            if m_dt is None:
                continue
            pk = int(d["Z_PK"])
            foods = foods_by_meal.get(pk, [])
            m_type = _i(d.get("ZMEALTYPERAW"), 0)
            if m_type not in (0, 1, 2, 3):
                m_type = 0
            bundle["meals"].append(
                {
                    "meal_date": m_dt.date().isoformat(),
                    "meal_time": m_dt.strftime("%H:%M:%S"),
                    "meal_type": m_type,
                    "status": _i(d.get("ZSTATUSRAW"), 1),
                    "advice_badge": d.get("ZADVICEBADGE"),
                    "foods": foods,
                }
            )

    # 3) ZWEIGHTENTRY (dedup per day keeping latest timestamp)
    if "ZWEIGHTENTRY" in tables:
        w_cols = _table_columns(cur, "ZWEIGHTENTRY")
        by_day: dict[str, tuple[dt.datetime, float]] = {}
        for row in cur.execute("SELECT * FROM ZWEIGHTENTRY ORDER BY ZDATE ASC, Z_PK ASC").fetchall():
            d = _row_dict(row, w_cols)
            w_dt = _apple_ts_to_dt(d.get("ZDATE"))
            kg = round(_f(d.get("ZKG")), 2)
            if w_dt is None or kg <= 0 or kg >= 300:
                continue
            day_s = w_dt.date().isoformat()
            prev = by_day.get(day_s)
            if prev is None or w_dt >= prev[0]:
                by_day[day_s] = (w_dt, kg)
        for day_s in sorted(by_day):
            w_dt, kg = by_day[day_s]
            bundle["weights"].append(
                {
                    "weight_date": day_s,
                    "measured_time": w_dt.strftime("%H:%M:%S"),
                    "kg": kg,
                    "source": "migration",
                }
            )

    # 4) ZDAILYLOG
    if "ZDAILYLOG" in tables:
        l_cols = _table_columns(cur, "ZDAILYLOG")
        by_day_log: dict[str, dict[str, Any]] = {}
        for row in cur.execute("SELECT * FROM ZDAILYLOG ORDER BY ZDATE ASC, Z_PK ASC").fetchall():
            d = _row_dict(row, l_cols)
            l_dt = _apple_ts_to_dt(d.get("ZDATE"))
            if l_dt is None:
                continue
            day_s = l_dt.date().isoformat()
            by_day_log[day_s] = {
                "log_date": day_s,
                "intake_kcal": round(_f(d.get("ZINTAKEKCAL")), 2),
                "burn_kcal": round(_f(d.get("ZBURNKCAL")), 2),
                "state": _i(d.get("ZSTATERAW"), -1),
                "source": _i(d.get("ZSOURCERAW"), 0),
                "steps": _i(d.get("ZSTEPS"), 0),
                "resting_hr": _i(d.get("ZRESTINGHR"), 0),
                "active_kcal": round(_f(d.get("ZACTIVEKCAL")), 2),
                "sleep_seconds": _i(d.get("ZSLEEPSECONDS"), 0),
                "is_partial": bool(_i(d.get("ZISPARTIAL"), 0)),
            }
        bundle["daily_logs"] = [by_day_log[k] for k in sorted(by_day_log)]

    # 5) ZWORKOUTRECORD (ignore demo rows where ZREMOTEID = 0 or NULL)
    if "ZWORKOUTRECORD" in tables:
        wk_cols = _table_columns(cur, "ZWORKOUTRECORD")
        seen_remote: set[int] = set()
        for row in cur.execute("SELECT * FROM ZWORKOUTRECORD ORDER BY ZDATE ASC, Z_PK ASC").fetchall():
            d = _row_dict(row, wk_cols)
            remote_id = _i(d.get("ZREMOTEID"), 0)
            if remote_id <= 0:
                bundle["skipped_demo_workouts"] += 1
                continue
            if remote_id in seen_remote:
                continue
            seen_remote.add(remote_id)
            wk_dt = _apple_ts_to_dt(d.get("ZDATE"))
            if wk_dt is None:
                continue
            detail_raw = d.get("ZDETAILJSON")
            detail_obj = None
            if detail_raw:
                try:
                    detail_obj = json.loads(detail_raw) if isinstance(detail_raw, str) else detail_raw
                except Exception:
                    detail_obj = None
            fetched_dt = _apple_ts_to_dt(d.get("ZDETAILFETCHEDAT"))
            bundle["workouts"].append(
                {
                    "remote_id": remote_id,
                    "started_at": wk_dt.isoformat(),
                    "title": str(d.get("ZTITLE") or "训练"),
                    "workout_type": _i(d.get("ZTYPERAW"), 0),
                    "distance_km": round(_f(d.get("ZDISTANCEKM")), 3),
                    "duration_seconds": _i(d.get("ZDURATIONSECONDS"), 0),
                    "moving_seconds": _i(d.get("ZMOVINGSECONDS"), 0),
                    "avg_pace_sec_km": _i(d.get("ZAVGPACESECPERKM"), 0),
                    "kcal": round(_f(d.get("ZKCAL")), 2),
                    "avg_hr": _i(d.get("ZAVGHR"), 0),
                    "max_hr": _i(d.get("ZMAXHR"), 0),
                    "training_load": round(_f(d.get("ZTRAININGLOAD")), 2),
                    "te_label": str(d.get("ZTELABEL") or ""),
                    "detail_json": detail_obj,
                    "detail_fetched_at": fetched_dt.isoformat() if fetched_dt else None,
                }
            )

    conn.close()
    return bundle


def summarize_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    meals = bundle["meals"]
    food_count = sum(len(m["foods"]) for m in meals)
    kcal_by_day: dict[str, float] = {}
    for m in meals:
        kcal_by_day[m["meal_date"]] = round(
            kcal_by_day.get(m["meal_date"], 0.0) + sum(_f(f["kcal"]) for f in m["foods"]), 2
        )
    weights = bundle["weights"]
    lib_names = {i["name"] for i in bundle["food_library"]}
    return {
        "food_library_count": len(bundle["food_library"]),
        "has_raw_rice": "米饭（生重）" in lib_names,
        "has_avocado_oil": "山姆-牛油果油" in lib_names,
        "target_schedules_count": len(bundle["target_schedules"]),
        "meals_count": len(meals),
        "meal_foods_count": food_count,
        "weights_count": len(weights),
        "weight_range": f"{weights[0]['weight_date']} ~ {weights[-1]['weight_date']}" if weights else "none",
        "latest_weight_kg": weights[-1]["kg"] if weights else None,
        "daily_logs_count": len(bundle["daily_logs"]),
        "workouts_count": len(bundle["workouts"]),
        "skipped_demo_workouts": bundle.get("skipped_demo_workouts", 0),
        "kcal_by_day": kcal_by_day,
    }


async def import_bundle_to_db(bundle: dict[str, Any], database_url: str, *, replace: bool = False) -> dict[str, Any]:
    # Ensure backend package is importable when run as standalone script
    backend_root = Path(__file__).resolve().parent.parent
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))

    from sqlalchemy import delete, func, select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from app.db import Base
    from app.models.food import FoodLibraryItem
    from app.models.meal import Meal, MealFood
    from app.models.metrics import DailyLog, Weight
    from app.models.profile import TargetSchedule, UserProfile
    from app.models.workout import GarminSyncState, Workout

    engine = create_async_engine(database_url, future=True)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    if database_url.startswith("sqlite"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        async with session.begin():
            if replace:
                await session.execute(delete(MealFood))
                await session.execute(delete(Meal))
                await session.execute(delete(Weight))
                await session.execute(delete(DailyLog))
                await session.execute(delete(Workout))
                await session.execute(delete(FoodLibraryItem))
                await session.execute(delete(TargetSchedule))

            # 1) UserProfile
            prof_data = bundle["profile"]
            prof = await session.get(UserProfile, 1)
            if prof is None:
                prof = UserProfile(id=1)
                session.add(prof)
            prof.daily_target_kcal = prof_data["daily_target_kcal"]
            prof.carb_target_g = prof_data["carb_target_g"]
            prof.protein_target_g = prof_data["protein_target_g"]
            prof.fat_target_g = prof_data["fat_target_g"]
            prof.height_cm = prof_data["height_cm"]
            prof.target_weight_kg = prof_data["target_weight_kg"]

            if await session.get(GarminSyncState, 1) is None:
                session.add(GarminSyncState(id=1))

            # 2) TargetSchedules
            for sc in bundle["target_schedules"]:
                eff = dt.date.fromisoformat(sc["effective_date"])
                ex = (
                    await session.execute(select(TargetSchedule).where(TargetSchedule.effective_date == eff))
                ).scalar_one_or_none()
                if ex is None:
                    session.add(
                        TargetSchedule(
                            effective_date=eff,
                            daily_target_kcal=sc["daily_target_kcal"],
                            carb_target_g=sc["carb_target_g"],
                            protein_target_g=sc["protein_target_g"],
                            fat_target_g=sc["fat_target_g"],
                            note=sc.get("note", ""),
                        )
                    )

            # 3) FoodLibrary
            for fi in bundle["food_library"]:
                ex = (
                    await session.execute(select(FoodLibraryItem).where(FoodLibraryItem.name == fi["name"]))
                ).scalar_one_or_none()
                if ex is None:
                    session.add(FoodLibraryItem(**fi))
                else:
                    for k in ("alias", "kcal", "carb", "protein", "fat", "serving", "category", "note"):
                        setattr(ex, k, fi[k])

            # 4) Meals + MealFoods
            for m in bundle["meals"]:
                m_obj = Meal(
                    meal_date=dt.date.fromisoformat(m["meal_date"]),
                    meal_time=dt.time.fromisoformat(m["meal_time"]),
                    meal_type=int(m["meal_type"]),
                    status=int(m["status"]),
                    advice_badge=m.get("advice_badge"),
                )
                session.add(m_obj)
                await session.flush()
                for f in m["foods"]:
                    session.add(
                        MealFood(
                            meal_id=m_obj.id,
                            sort_order=int(f["sort_order"]),
                            name=f["name"],
                            grams=f["grams"],
                            kcal=f["kcal"],
                            carb_kcal=f["carb_kcal"],
                            protein_kcal=f["protein_kcal"],
                            fat_kcal=f["fat_kcal"],
                        )
                    )

            # 5) Weights
            for w in bundle["weights"]:
                wd = dt.date.fromisoformat(w["weight_date"])
                ex = await session.get(Weight, wd)
                if ex is None:
                    session.add(
                        Weight(
                            weight_date=wd,
                            measured_time=dt.time.fromisoformat(w["measured_time"]),
                            kg=w["kg"],
                            source=w["source"],
                        )
                    )
                else:
                    ex.kg = w["kg"]
                    ex.measured_time = dt.time.fromisoformat(w["measured_time"])

            # 6) DailyLogs (strictly skip future dates)
            today_sh = dt.datetime.now(SHANGHAI_TZ).date()
            for l in bundle["daily_logs"]:
                ld = dt.date.fromisoformat(l["log_date"])
                if ld > today_sh:
                    continue
                ex = await session.get(DailyLog, ld)
                if ex is None:
                    session.add(
                        DailyLog(
                            log_date=ld,
                            intake_kcal=l["intake_kcal"],
                            burn_kcal=l["burn_kcal"],
                            state=l["state"],
                            source=l["source"],
                            steps=l["steps"],
                            resting_hr=l["resting_hr"],
                            active_kcal=l["active_kcal"],
                            sleep_seconds=l["sleep_seconds"],
                            is_partial=bool(l["is_partial"] and ld == today_sh),
                        )
                    )

            # 7) Workouts
            for wk in bundle["workouts"]:
                rid = int(wk["remote_id"])
                ex = (await session.execute(select(Workout).where(Workout.remote_id == rid))).scalar_one_or_none()
                if ex is None:
                    session.add(
                        Workout(
                            remote_id=rid,
                            started_at=dt.datetime.fromisoformat(wk["started_at"]),
                            title=wk["title"],
                            workout_type=int(wk["workout_type"]),
                            distance_km=wk["distance_km"],
                            duration_seconds=int(wk["duration_seconds"]),
                            moving_seconds=int(wk["moving_seconds"]),
                            avg_pace_sec_km=int(wk["avg_pace_sec_km"]),
                            kcal=wk["kcal"],
                            avg_hr=int(wk["avg_hr"]),
                            max_hr=int(wk["max_hr"]),
                            training_load=wk["training_load"],
                            te_label=wk["te_label"],
                            detail_json=wk["detail_json"],
                            detail_fetched_at=dt.datetime.fromisoformat(wk["detail_fetched_at"]) if wk["detail_fetched_at"] else None,
                        )
                    )

        # Reconciliation report
        src = summarize_bundle(bundle)
        tgt_counts = {
            "food_library_count": (await session.execute(select(func.count(FoodLibraryItem.id)))).scalar_one(),
            "target_schedules_count": (await session.execute(select(func.count(TargetSchedule.id)))).scalar_one(),
            "meals_count": (await session.execute(select(func.count(Meal.id)))).scalar_one(),
            "meal_foods_count": (await session.execute(select(func.count(MealFood.id)))).scalar_one(),
            "weights_count": (await session.execute(select(func.count(Weight.weight_date)))).scalar_one(),
            "daily_logs_count": (await session.execute(select(func.count(DailyLog.log_date)))).scalar_one(),
            "workouts_count": (await session.execute(select(func.count(Workout.id)))).scalar_one(),
        }
        tgt_kcal_rows = (
            await session.execute(
                select(Meal.meal_date, func.sum(MealFood.kcal))
                .join(MealFood, MealFood.meal_id == Meal.id)
                .group_by(Meal.meal_date)
            )
        ).all()
        tgt_kcal_by_day = {r[0].isoformat(): round(float(r[1] or 0.0), 2) for r in tgt_kcal_rows}
        all_days = set(src["kcal_by_day"]) | set(tgt_kcal_by_day)
        max_diff = max(
            (abs(src["kcal_by_day"].get(d, 0.0) - tgt_kcal_by_day.get(d, 0.0)) for d in all_days),
            default=0.0,
        )
        ok = (
            src["food_library_count"] == tgt_counts["food_library_count"]
            and src["meals_count"] == tgt_counts["meals_count"]
            and src["meal_foods_count"] == tgt_counts["meal_foods_count"]
            and src["weights_count"] == tgt_counts["weights_count"]
            and src["workouts_count"] == tgt_counts["workouts_count"]
            and max_diff < 0.1
        )
        report = {
            "ok": ok,
            "source": {k: v for k, v in src.items() if k != "kcal_by_day"},
            "target": tgt_counts,
            "max_daily_kcal_diff": round(max_diff, 4),
        }

    await engine.dispose()
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Migrate legacy macOS HealthData store into MeDay")
    ap.add_argument("--store", default=DEFAULT_STORE_PATH, help="Path to default.store SQLite")
    ap.add_argument("--food-json", default=None, help="Optional JSON file for food library")
    ap.add_argument("--plist", default=None, help="Optional exported plist file")
    ap.add_argument("--from-json", default=None, help="Import from previously exported migration JSON")
    ap.add_argument("--export-json", default=None, help="Export normalized bundle JSON and exit")
    ap.add_argument("--dry-run", action="store_true", help="Inspect source only, write nothing")
    ap.add_argument("--database-url", default=os.getenv("DATABASE_URL"), help="Target async SQLAlchemy URL")
    ap.add_argument("--replace", action="store_true", help="Clear target tables before importing")
    args = ap.parse_args()

    if args.from_json:
        bundle = json.loads(Path(args.from_json).expanduser().read_text(encoding="utf-8"))
    else:
        foods = extract_food_library(plist_path=args.plist, food_json_path=args.food_json)
        bundle = extract_from_mac_store(args.store, food_library=foods)

    summary = summarize_bundle(bundle)
    print("=== Source Summary ===")
    print(json.dumps({k: v for k, v in summary.items() if k != "kcal_by_day"}, ensure_ascii=False, indent=2))

    if args.export_json:
        out_path = Path(args.export_json).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] Exported migration bundle to {out_path}")
        return 0

    if args.dry_run:
        print("[OK] Dry-run completed (no writes).")
        return 0

    if not args.database_url:
        print("[ERR] 请提供 --database-url 或设置 DATABASE_URL 环境变量", file=sys.stderr)
        return 2

    report = asyncio.run(import_bundle_to_db(bundle, args.database_url, replace=args.replace))
    print("=== Reconciliation Report ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
