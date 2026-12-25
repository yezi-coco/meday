from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MeDay API"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+asyncpg://meday:meday@localhost:5432/meday"
    app_token: str = ""
    agent_token: str = ""
    timezone: str = "Asia/Shanghai"
    enable_scheduler: bool = True
    draft_ttl_minutes: int = 30

    garmin_is_cn: bool = True
    garmin_tokens_dir: str = "/data/garmin_tokens"
    garmin_sync_cron_hours: str = "7,13,22"
    garmin_auto_cooldown_minutes: int = 60
    workout_detail_cache_days: int = 30

    @property
    def sync_hours(self) -> list[int]:
        hours: list[int] = []
        for part in self.garmin_sync_cron_hours.split(","):
            part = part.strip()
            if part.isdigit():
                h = int(part)
                if 0 <= h <= 23:
                    hours.append(h)
        return sorted(set(hours)) or [7, 13, 22]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
