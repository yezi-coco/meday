from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.errors import ok_response
from app.time_utils import now_shanghai

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(session: AsyncSession = Depends(get_session)) -> dict:
    settings = get_settings()
    db_ok = True
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return ok_response(
        {
            "status": "ok" if db_ok else "degraded",
            "service": settings.app_name,
            "version": settings.app_version,
            "db_ok": db_ok,
            "time": now_shanghai().isoformat(timespec="seconds"),
        }
    )
