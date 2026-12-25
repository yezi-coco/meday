from __future__ import annotations

import datetime as dt

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.weight_service import upsert_weight
from app.time_utils import today_shanghai
from tests.conftest import AGENT_HEADERS, APP_HEADERS


async def test_health_and_dual_token_auth(client: AsyncClient) -> None:
    # Public health endpoint
    r = await client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["data"]["status"] == "ok" and body["data"]["db_ok"] is True

    # Missing token -> 401
    r = await client.get("/api/v1/profile")
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"

    # APP_TOKEN can read
    r = await client.get("/api/v1/profile", headers=APP_HEADERS)
    assert r.status_code == 200 and r.json()["data"]["base"]["kcal"] == 1900

    # APP_TOKEN cannot write -> 403
    r = await client.post("/api/v1/library", headers=APP_HEADERS, json={"name": "测试", "kcal": 100})
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"

    # AGENT_TOKEN via X-MeDay-Token also works
    r = await client.get("/api/v1/profile", headers={"X-MeDay-Token": "test_agent_token"})
    assert r.status_code == 200


async def test_library_kj_conversion_and_meal_sorting(client: AsyncClient) -> None:
    # Upsert packaged food with kJ -> kcal (836.8 / 4.184 = 200)
    r = await client.post(
        "/api/v1/library",
        headers=AGENT_HEADERS,
        json={"name": "圣农-鸡胸肉", "alias": "鸡胸肉", "energy_kj": 836.8, "carb": 0, "protein": 24, "fat": 4, "category": "蛋白质"},
    )
    assert r.status_code == 200
    item = r.json()["data"]
    assert item["kcal"] == pytest.approx(200.0, abs=0.1)

    # Search by alias
    r = await client.get("/api/v1/library?q=鸡胸肉", headers=APP_HEADERS)
    assert r.status_code == 200 and r.json()["data"]["count"] == 1

    # Add meal with intentionally scrambled order: side -> oil -> staple
    r = await client.post(
        "/api/v1/meals",
        headers=AGENT_HEADERS,
        json={
            "date": "today",
            "type": "lunch",
            "foods": [
                {"name": "圣农-鸡胸肉", "grams": 100},
                {"name": "油", "grams": 10},
                {"name": "米饭（生重）", "grams": 75},
            ],
        },
    )
    assert r.status_code == 200
    meal = r.json()["data"]
    names = [f["name"] for f in meal["foods"]]
    # Must sort: staple -> oil -> sides
    assert names == ["米饭（生重）", "山姆-牛油果油", "圣农-鸡胸肉"]
    # 75g raw rice (259.5) + 10g oil (88.4) + 100g chicken (200) = 547.9
    assert meal["kcal"] == pytest.approx(547.9, abs=0.2)

    # Update grams of chicken -> 150g scales proportionally (200 -> 300)
    chicken_id = meal["foods"][2]["id"]
    r = await client.patch(f"/api/v1/foods/{chicken_id}", headers=AGENT_HEADERS, json={"grams": 150})
    assert r.status_code == 200 and r.json()["data"]["kcal"] == pytest.approx(300.0, abs=0.1)

    # Delete all foods removes empty meal card
    for f in meal["foods"]:
        dr = await client.delete(f"/api/v1/foods/{f['id']}", headers=AGENT_HEADERS)
        assert dr.status_code == 200
    mr = await client.get("/api/v1/meals?date=today", headers=APP_HEADERS)
    assert mr.json()["data"]["meals"] == []


async def test_weights_raw_and_garmin_authority(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    today = today_shanghai()
    # Agent clothed reading subtracts 0.2 kg
    r = await client.post(
        "/api/v1/weights",
        headers=AGENT_HEADERS,
        json={"date": today.isoformat(), "kg": 63.65, "raw_clothed": True},
    )
    assert r.status_code == 200 and r.json()["data"]["kg"] == pytest.approx(63.45, abs=0.01)

    # Garmin scale overwrites agent
    async with session_factory() as s:
        res = await upsert_weight(s, today, 63.20, "07:50", source="garmin")
        assert res["source"] == "garmin" and res["kg"] == 63.2

    # Subsequent agent write without force does NOT overwrite Garmin
    r = await client.post(
        "/api/v1/weights",
        headers=AGENT_HEADERS,
        json={"date": today.isoformat(), "kg": 64.0},
    )
    assert r.status_code == 200
    assert r.json()["data"]["skipped_due_to_garmin_authority"] is True
    assert r.json()["data"]["kg"] == 63.2


async def test_profile_scheduled_target(client: AsyncClient) -> None:
    tomorrow = (today_shanghai() + dt.timedelta(days=1)).isoformat()
    r = await client.patch(
        "/api/v1/profile",
        headers=AGENT_HEADERS,
        json={"kcal": 1800, "carbG": 235, "proteinG": 80, "fatG": 58, "effectiveDate": tomorrow, "note": "下调"},
    )
    assert r.status_code == 200
    prof = r.json()["data"]
    assert prof["today_effective"]["kcal"] == 1900
    assert prof["scheduled"]["kcal"] == 1800
    assert prof["scheduled"]["effective_date"] == tomorrow
