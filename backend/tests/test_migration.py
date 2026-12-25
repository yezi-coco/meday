from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

SCRIPT_PATH = Path("/Users/yezi/MeDay/backend/scripts/migrate_from_mac.py")
spec = importlib.util.spec_from_file_location("migrate_from_mac", SCRIPT_PATH)
assert spec and spec.loader
mig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mig)


def _create_synthetic_core_data_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE ZUSERPROFILE (
            Z_PK INTEGER PRIMARY KEY,
            ZDAILYTARGETKCAL REAL, ZCARBTARGETG REAL, ZPROTEINTARGETG REAL, ZFATTARGETG REAL,
            ZHEIGHTCM REAL, ZTARGETWEIGHTKG REAL,
            ZSCHEDULEDTARGETKCAL REAL, ZSCHEDULEDCARBTARGETG REAL,
            ZSCHEDULEDPROTEINTARGETG REAL, ZSCHEDULEDFATTARGETG REAL, ZSCHEDULEDEFFECTIVEDATE REAL
        );
        CREATE TABLE ZMEALRECORD (
            Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZMEALTYPERAW INTEGER, ZSTATUSRAW INTEGER, ZADVICEBADGE TEXT
        );
        CREATE TABLE ZFOODENTRY (
            Z_PK INTEGER PRIMARY KEY, ZMEAL INTEGER, ZNAME TEXT,
            ZGRAMS REAL, ZKCAL REAL, ZCARBKCAL REAL, ZPROTEINKCAL REAL, ZFATKCAL REAL
        );
        CREATE TABLE ZWEIGHTENTRY (Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZKG REAL);
        CREATE TABLE ZDAILYLOG (
            Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZINTAKEKCAL REAL, ZBURNKCAL REAL,
            ZSTATERAW INTEGER, ZSOURCERAW INTEGER, ZSTEPS INTEGER, ZRESTINGHR INTEGER,
            ZACTIVEKCAL REAL, ZSLEEPSECONDS INTEGER, ZISPARTIAL INTEGER
        );
        CREATE TABLE ZWORKOUTRECORD (
            Z_PK INTEGER PRIMARY KEY, ZDATE REAL, ZTITLE TEXT, ZTYPERAW INTEGER,
            ZDISTANCEKM REAL, ZDURATIONSECONDS INTEGER, ZAVGPACESECPERKM INTEGER, ZKCAL REAL,
            ZREMOTEID INTEGER, ZAVGHR INTEGER, ZMAXHR INTEGER, ZMOVINGSECONDS INTEGER,
            ZTRAININGLOAD REAL, ZTELABEL TEXT, ZDETAILJSON TEXT, ZDETAILFETCHEDAT REAL
        );
        """
    )

    def to_apple(d: dt.datetime) -> float:
        return d.timestamp() - mig.APPLE_EPOCH_OFFSET

    tz = mig.SHANGHAI_TZ
    yest = dt.datetime(2026, 12, 24, 12, 30, tzinfo=tz)
    eff = dt.datetime(2026, 12, 28, 0, 0, tzinfo=tz)
    cur.execute(
        "INSERT INTO ZUSERPROFILE VALUES (1, 1900, 265, 80, 58, 176, 60.0, 1800, 240, 82, 56, ?)",
        (to_apple(eff),),
    )
    cur.execute("INSERT INTO ZMEALRECORD VALUES (1, ?, 1, 1, NULL)", (to_apple(yest),))
    cur.execute("INSERT INTO ZFOODENTRY VALUES (1, 1, '米饭（生重）', 80, 276.8, 249.28, 23.68, 5.76)")
    cur.execute("INSERT INTO ZFOODENTRY VALUES (2, 1, '山姆-牛油果油', 8, 70.72, 0, 0, 72)")
    cur.execute("INSERT INTO ZWEIGHTENTRY VALUES (1, ?, 63.45)", (to_apple(yest),))
    cur.execute(
        "INSERT INTO ZDAILYLOG VALUES (1, ?, 347.52, 2080.0, 0, 1, 8200, 48, 400.0, 27000, 0)",
        (to_apple(yest),),
    )
    # One demo workout (ZREMOTEID = 0 -> must be skipped!) and one real Garmin workout
    cur.execute("INSERT INTO ZWORKOUTRECORD VALUES (1, ?, '示例跑步', 0, 5.0, 1800, 360, 320, 0, 145, 168, 1780, 80, '', NULL, NULL)", (to_apple(yest),))
    cur.execute("INSERT INTO ZWORKOUTRECORD VALUES (2, ?, '户外晨跑', 0, 8.12, 2900, 357, 562, 659066382, 151, 172, 2855, 138, 'AEROBIC_BASE', '{\"hr\":[120,150]}', ?)", (to_apple(yest), to_apple(yest)))
    conn.commit()
    conn.close()


async def test_migration_end_to_end_reconciliation(tmp_path: Path) -> None:
    src_db = tmp_path / "default.store"
    _create_synthetic_core_data_db(src_db)
    food_json = tmp_path / "foods.json"
    food_json.write_text(
        json.dumps(
            [
                {"name": "米饭（生重）", "kcal": 346, "carb": 77.9, "protein": 7.4, "fat": 0.8, "category": "主食"},
                {"name": "山姆-牛油果油", "kcal": 884, "carb": 0, "protein": 0, "fat": 100, "category": "油脂"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    foods = mig.extract_food_library(food_json_path=str(food_json))
    bundle = mig.extract_from_mac_store(str(src_db), food_library=foods)

    # JSON round-trip check
    exported = tmp_path / "bundle.json"
    exported.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    loaded = json.loads(exported.read_text(encoding="utf-8"))

    summary = mig.summarize_bundle(loaded)
    assert summary["has_raw_rice"] is True
    assert summary["has_avocado_oil"] is True
    assert summary["skipped_demo_workouts"] == 1
    assert summary["workouts_count"] == 1
    assert summary["target_schedules_count"] == 1

    target_db = tmp_path / "meday_test.db"
    report = await mig.import_bundle_to_db(loaded, f"sqlite+aiosqlite:///{target_db}", replace=True)
    assert report["ok"] is True
    assert report["max_daily_kcal_diff"] == pytest.approx(0.0, abs=0.01)
    assert report["target"]["meals_count"] == 1
    assert report["target"]["meal_foods_count"] == 2
    assert report["target"]["weights_count"] == 1
    assert report["target"]["workouts_count"] == 1
    assert report["target"]["food_library_count"] == 2
    assert report["target"]["target_schedules_count"] == 1
