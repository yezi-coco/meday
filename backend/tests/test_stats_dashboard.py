from __future__ import annotations

import datetime as dt

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.metrics import DailyLog
from app.services.garmin_service import _acwr, _hr_series, _km_splits
from app.services.nutrition_calc import garmin_burn_kcal
from app.services.stats_service import compute_heat_state, is_unusable_day
from app.time_utils import today_shanghai
from tests.conftest import AGENT_HEADERS, APP_HEADERS


def test_heat_state_rules_and_today_under_50_stays_green() -> None:
    # Today in-progress < 50% MUST stay green ('good')
    assert compute_heat_state(intake=400, target=1900, burn=2100, is_today=True) == "good"
    # Past day < 50% MUST be gray ('missing')
    assert compute_heat_state(intake=400, target=1900, burn=2100, is_today=False) == "missing"
    # <= 105% good
    assert compute_heat_state(intake=1995, target=1900, burn=2100, is_today=False) == "good"
    # > 105% and <= burn -> warn (amber)
    assert compute_heat_state(intake=2050, target=1900, burn=2100, is_today=False) == "warn"
    # > burn -> over (red)
    assert compute_heat_state(intake=2250, target=1900, burn=2100, is_today=False) == "over"


def test_unusable_day_and_garmin_formulas() -> None:
    today = dt.date(2026, 12, 25)
    yest = today - dt.timedelta(days=1)
    assert is_unusable_day(yest, {0, 1}, today) is True       # missing dinner
    assert is_unusable_day(yest, {0, 1, 2}, today) is False   # complete
    assert is_unusable_day(today, {0}, today) is False        # today never unusable
    assert garmin_burn_kcal(500) == pytest.approx(1850 + 500 * 0.575, abs=0.01)


def test_garmin_detail_parsers() -> None:
    rows = [{"sumDuration": i * 10, "sumDistance": i * 50, "directHeartRate": 120 + i} for i in range(45)]
    step, hr = _hr_series(rows, 440)
    assert step > 0 and len(hr) > 5
    splits = _km_splits(rows)
    # First positive distance point starts at t=10s (d=50m), reaches 1000m at t=200s -> 190s
    assert len(splits) == 2 and splits[0]["km"] == 1 and splits[0]["seconds"] == 190
    acwr = _acwr(
        [{"startLocal": "2026-12-24T08:00:00", "activityTrainingLoad": 100}],
        dt.date(2026, 12, 25),
    )
    assert acwr["acute7"] == 100.0 and acwr["chronicWeekly"] == 25.0 and acwr["value"] == 4.0


async def test_dashboard_chronological_order_and_ai_context(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    today = today_shanghai()
    yest = today - dt.timedelta(days=1)

    # Yesterday complete day + Garmin burn
    for mt in ("breakfast", "lunch", "dinner"):
        await client.post(
            "/api/v1/meals",
            headers=AGENT_HEADERS,
            json={"date": yest.isoformat(), "type": mt, "foods": [{"name": "米饭（生重）", "grams": 150}]},
        )
    async with session_factory() as s:
        log = await s.get(DailyLog, yest)
        assert log is not None
        log.burn_kcal = garmin_burn_kcal(400)  # 2080
        log.is_partial = False
        await s.commit()

    # Today: breakfast + afternoonTea + dinner (inserted out of order)
    for mt in ("dinner", "breakfast", "afternoonTea"):
        await client.post(
            "/api/v1/meals",
            headers=AGENT_HEADERS,
            json={"date": today.isoformat(), "type": mt, "foods": [{"name": "米饭（生重）", "grams": 40}]},
        )
    await client.post("/api/v1/weights", headers=AGENT_HEADERS, json={"date": yest.isoformat(), "kg": 63.8})
    await client.post("/api/v1/weights", headers=AGENT_HEADERS, json={"date": today.isoformat(), "kg": 63.45})

    dr = await client.get("/api/v1/dashboard?date=today&scope=week", headers=APP_HEADERS)
    assert dr.status_code == 200
    dash = dr.json()["data"]
    assert dash["day"]["heat_state"] == "good"  # today < 50% stays green!
    assert [m["type"] for m in dash["meals"]] == ["breakfast", "afternoonTea", "dinner"]
    assert dash["calibrated_avg_burn_7d"] == pytest.approx(2080.0, abs=0.1)
    assert dash["weights"]["bmi"]["zone"] == "normal"

    ar = await client.get("/api/v1/ai/context?days=7", headers=APP_HEADERS)
    assert ar.status_code == 200
    ctx = ar.json()["data"]
    assert ctx["summary"]["complete_days"] == 1
    assert ctx["summary"]["actual_weight_delta_kg"] == pytest.approx(-0.35, abs=0.01)
