from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_read_sync
from app.db import get_session
from app.errors import ok_response
from app.services.ai_context_service import build_ai_context

router = APIRouter(prefix="/api/v1/ai", tags=["ai"], dependencies=[Depends(require_read_sync)])


@router.get("/context")
async def get_ai_context(
    days: int = Query(default=14, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
) -> dict:
    return ok_response(await build_ai_context(session, days=days))
