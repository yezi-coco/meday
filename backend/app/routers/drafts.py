from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_rw
from app.db import get_session
from app.errors import ok_response
from app.schemas.api import DraftPatchRequest, MealPreviewRequest
from app.services.draft_service import commit_draft, patch_draft, preview_meals

router = APIRouter(prefix="/api/v1/meals", tags=["drafts"], dependencies=[Depends(require_admin_rw)])


@router.post("/preview")
async def preview_meals_endpoint(
    payload: MealPreviewRequest,
    commit_if_matched: bool = Query(default=False),
    session: AsyncSession = Depends(get_session),
) -> dict:
    data = await preview_meals(session, payload.entries, commit_if_matched=commit_if_matched)
    return ok_response(data)


@router.patch("/drafts/{draft_id}")
async def patch_draft_endpoint(
    draft_id: str,
    payload: DraftPatchRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    data = await patch_draft(
        session, draft_id, payload.items, save_to_library=payload.save_to_library
    )
    return ok_response(data)


@router.post("/drafts/{draft_id}/commit")
async def commit_draft_endpoint(
    draft_id: str,
    session: AsyncSession = Depends(get_session),
) -> dict:
    data = await commit_draft(session, draft_id)
    return ok_response(data)
