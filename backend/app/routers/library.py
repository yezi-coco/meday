from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_rw, require_read_sync
from app.db import get_session
from app.errors import ok_response
from app.schemas.api import LibraryUpsertRequest
from app.services.library_service import (
    delete_library_item,
    list_library,
    serialize_library_item,
    upsert_library_item,
)

router = APIRouter(prefix="/api/v1/library", tags=["library"])


@router.get("", dependencies=[Depends(require_read_sync)])
async def get_library(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    items = await list_library(session, q=q, category=category)
    return ok_response({"count": len(items), "items": items})


@router.post("", dependencies=[Depends(require_admin_rw)])
async def create_or_update_library(
    payload: LibraryUpsertRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    item = await upsert_library_item(session, payload)
    await session.commit()
    return ok_response(serialize_library_item(item))


@router.delete("/{item_id}", dependencies=[Depends(require_admin_rw)])
async def remove_library_item(
    item_id: int,
    session: AsyncSession = Depends(get_session),
) -> dict:
    await delete_library_item(session, item_id)
    return ok_response({"deleted_id": item_id})
