from __future__ import annotations

import datetime as dt

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.draft import MealDraft
from app.models.metrics import DailyLog
from app.time_utils import now_shanghai, today_shanghai
from tests.conftest import AGENT_HEADERS, APP_HEADERS


async def test_case1_batch_meal_prep_draft_patch_commit(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Seed known food
    await client.post(
        "/api/v1/library",
        headers=AGENT_HEADERS,
        json={"name": "圣农-鸡胸肉", "kcal": 133, "carb": 0, "protein": 24, "fat": 4, "category": "蛋白质"},
    )

    today = today_shanghai()
    future_dates = [(today + dt.timedelta(days=i)).isoformat() for i in range(1, 6)]

    # 1) Preview 5 days of meal prep in ONE call
    r = await client.post(
        "/api/v1/meals/preview",
        headers=AGENT_HEADERS,
        json={
            "entries": [
                {
                    "dates": future_dates[:3],
                    "type": "lunch",
                    "foods": [
                        {"name": "米饭（生重）", "grams": 75},
                        {"name": "油", "grams": 20},
                        {"name": "小象超市糯米笋", "grams": 100},
                        {"name": "圣农-鸡胸肉", "grams": 90},
                    ],
                },
                {
                    "dates": future_dates[3:],
                    "type": "lunch",
                    "foods": [
                        {"name": "米饭（生重）", "grams": 75},
                        {"name": "油", "grams": 20},
                        {"name": "圣农-鸡胸肉", "grams": 100},
                    ],
                },
            ]
        },
    )
    assert r.status_code == 200
    preview = r.json()["data"]
    assert preview["committed"] is False
    assert preview["all_matched"] is False
    assert preview["unmatched"] == ["小象超市糯米笋"]
    draft_id = preview["draft_id"]

    # Committing while unmatched must fail with 400
    bad_commit = await client.post(f"/api/v1/meals/drafts/{draft_id}/commit", headers=AGENT_HEADERS)
    assert bad_commit.status_code == 400 and bad_commit.json()["code"] == "DRAFT_HAS_UNMATCHED"

    # 2) Patch ONLY the unmatched item and request save_to_library
    pr = await client.patch(
        f"/api/v1/meals/drafts/{draft_id}",
        headers=AGENT_HEADERS,
        json={
            "save_to_library": True,
            "items": [
                {"name": "小象超市糯米笋", "kcal": 25, "carb": 4.2, "protein": 1.9, "fat": 0.2, "category": "蔬菜"}
            ],
        },
    )
    assert pr.status_code == 200
    patched = pr.json()["data"]
    assert patched["all_matched"] is True and patched["unmatched"] == []
    assert patched["pending_library_count"] == 1

    # Library must NOT be polluted before commit
    lib_before = await client.get("/api/v1/library?q=糯米笋", headers=APP_HEADERS)
    assert lib_before.json()["data"]["count"] == 0

    # 3) Commit with just draft_id (zero repeated meal JSON!)
    cr = await client.post(f"/api/v1/meals/drafts/{draft_id}/commit", headers=AGENT_HEADERS)
    assert cr.status_code == 200
    committed = cr.json()["data"]
    assert committed["committed_meals"] == 5
    assert committed["saved_to_library"] == ["小象超市糯米笋"]

    # Now library contains the patched food
    lib_after = await client.get("/api/v1/library?q=糯米笋", headers=APP_HEADERS)
    assert lib_after.json()["data"]["count"] == 1

    # Future dates must NOT create DailyLog rows
    async with session_factory() as s:
        for d_str in future_dates:
            assert await s.get(DailyLog, dt.date.fromisoformat(d_str)) is None

    # Double commit must return 409
    dup = await client.post(f"/api/v1/meals/drafts/{draft_id}/commit", headers=AGENT_HEADERS)
    assert dup.status_code == 409 and dup.json()["code"] == "DRAFT_ALREADY_COMMITTED"


async def test_case2_auto_commit_vs_unmatched_external_food(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/library",
        headers=AGENT_HEADERS,
        json={"name": "悦鲜活牛奶", "kcal": 66, "carb": 4.8, "protein": 3.6, "fat": 3.8, "category": "乳制品"},
    )
    await client.post(
        "/api/v1/library",
        headers=AGENT_HEADERS,
        json={"name": "猕猴桃", "kcal": 61, "carb": 14.7, "protein": 1.1, "fat": 0.5, "category": "水果"},
    )

    # A) All matched single meal -> auto-commits in 1 round!
    r = await client.post(
        "/api/v1/meals/preview?commit_if_matched=true",
        headers=AGENT_HEADERS,
        json={
            "entries": [
                {
                    "dates": ["today"],
                    "type": "dinner",
                    "foods": [
                        {"name": "悦鲜活牛奶", "grams": 100},
                        {"name": "猕猴桃", "grams": 80},
                    ],
                }
            ]
        },
    )
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["committed"] is True and d["draft_id"] is None
    assert d["commit"]["today_budget"]["intake_kcal"] == pytest.approx(66.0 + 61.0 * 0.8, abs=0.2)

    # B) External unmatched food -> returns draft instead of committing
    r2 = await client.post(
        "/api/v1/meals/preview?commit_if_matched=true",
        headers=AGENT_HEADERS,
        json={
            "entries": [
                {
                    "dates": ["today"],
                    "type": "afternoonTea",
                    "foods": [{"name": "肯德基蛋挞", "grams": 1}, {"name": "薯条小份", "grams": 1}],
                }
            ]
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["committed"] is False and d2["all_matched"] is False
    assert d2["unmatched"] == ["肯德基蛋挞", "薯条小份"]


async def test_expired_draft_rejected(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as s:
        s.add(
            MealDraft(
                id="d_exp01",
                payload_json={"meals": [], "pending_library_items": []},
                unmatched_json=[],
                all_matched=True,
                expires_at=now_shanghai() - dt.timedelta(minutes=5),
            )
        )
        await s.commit()

    r = await client.post("/api/v1/meals/drafts/d_exp01/commit", headers=AGENT_HEADERS)
    assert r.status_code == 410 and r.json()["code"] == "DRAFT_EXPIRED"
