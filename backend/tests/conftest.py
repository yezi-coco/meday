from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Configure test env BEFORE importing app modules
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["APP_TOKEN"] = "test_app_token"
os.environ["AGENT_TOKEN"] = "test_agent_token"
os.environ["ENABLE_SCHEDULER"] = "false"

from app.config import get_settings  # noqa: E402
from app.db import Base, ensure_seed_rows, get_session  # noqa: E402
from app.main import create_app  # noqa: E402
import app.models  # noqa: F401, E402

APP_HEADERS = {"Authorization": "Bearer test_app_token"}
AGENT_HEADERS = {"Authorization": "Bearer test_agent_token"}


@pytest.fixture()
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    get_settings.cache_clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        await ensure_seed_rows(session)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture()
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    app = create_app(init_db=False, enable_scheduler=False)

    async def _override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
