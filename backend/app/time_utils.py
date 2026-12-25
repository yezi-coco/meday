from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def now_shanghai() -> dt.datetime:
    return dt.datetime.now(SHANGHAI_TZ)


def today_shanghai() -> dt.date:
    return now_shanghai().date()


def parse_date_str(value: str | dt.date | None, *, default_today: bool = True) -> dt.date:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    if value is None or str(value).strip() == "":
        if default_today:
            return today_shanghai()
        raise ValueError("日期不能为空")
    s = str(value).strip().lower()
    today = today_shanghai()
    if s in ("today", "今天"):
        return today
    if s in ("yesterday", "昨天"):
        return today - dt.timedelta(days=1)
    if s in ("tomorrow", "明天"):
        return today + dt.timedelta(days=1)
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError as exc:
        raise ValueError(f"无法解析日期: {value}，请使用 YYYY-MM-DD 或 today/yesterday/tomorrow") from exc


def parse_time_str(value: str | dt.time | None, fallback: dt.time) -> dt.time:
    if isinstance(value, dt.time):
        return value
    if not value:
        return fallback
    s = str(value).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return dt.datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    return fallback


def ensure_aware_shanghai(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=SHANGHAI_TZ)
    return value.astimezone(SHANGHAI_TZ)
