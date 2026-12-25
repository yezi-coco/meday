from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI

from app.config import get_settings
from app.db import dispose_engine, ensure_seed_rows, get_session_factory, init_engine
from app.errors import register_error_handlers
from app.routers import ai, dashboard, days, drafts, garmin, health, library, meals, profile, weights, workouts
from app.services.draft_service import cleanup_expired_drafts
from app.services.garmin_service import clear_stale_partial_flags, sync_garmin
from app.time_utils import SHANGHAI_TZ

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger(__name__)


async def _scheduled_garmin_sync() -> None:
    factory = get_session_factory()
    async with factory() as session:
        try:
            await sync_garmin(session, days=None, is_manual=False)
        except Exception as exc:
            logger.warning("scheduled garmin sync failed: %s", exc)


async def _scheduled_cleanup() -> None:
    factory = get_session_factory()
    async with factory() as session:
        try:
            await clear_stale_partial_flags(session)
            await cleanup_expired_drafts(session)
        except Exception as exc:
            logger.warning("scheduled cleanup failed: %s", exc)


def create_app(*, init_db: bool = True, enable_scheduler: bool | None = None) -> FastAPI:
    settings = get_settings()
    use_scheduler = settings.enable_scheduler if enable_scheduler is None else enable_scheduler

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        scheduler: AsyncIOScheduler | None = None
        if init_db:
            init_engine(settings.database_url)
            factory = get_session_factory()
            async with factory() as session:
                await ensure_seed_rows(session)
        if use_scheduler:
            scheduler = AsyncIOScheduler(timezone=SHANGHAI_TZ)
            for h in settings.sync_hours:
                minute = 30 if h == 7 else 0
                scheduler.add_job(
                    _scheduled_garmin_sync,
                    CronTrigger(hour=h, minute=minute, timezone=SHANGHAI_TZ),
                    id=f"garmin_sync_{h}",
                    replace_existing=True,
                )
            scheduler.add_job(
                _scheduled_cleanup,
                CronTrigger(hour=0, minute=5, timezone=SHANGHAI_TZ),
                id="nightly_cleanup",
                replace_existing=True,
            )
            scheduler.add_job(
                _scheduled_cleanup,
                CronTrigger(minute=15, timezone=SHANGHAI_TZ),
                id="hourly_draft_cleanup",
                replace_existing=True,
            )
            scheduler.start()
            logger.info("scheduler started (garmin hours=%s)", settings.sync_hours)
        yield
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        if init_db:
            await dispose_engine()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="MeDay 自托管健康与饮食数据中台（零内置大模型，方案 A 轻量 CLI + Draft→Commit）",
        lifespan=lifespan,
    )
    register_error_handlers(application)

    for router in (
        health.router,
        dashboard.router,
        drafts.router,
        meals.router,
        weights.router,
        days.router,
        library.router,
        profile.router,
        workouts.router,
        garmin.router,
        ai.router,
    ):
        application.include_router(router)

    return application


app = create_app()
