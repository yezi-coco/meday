from __future__ import annotations

import secrets
from typing import Literal

from fastapi import Depends, Header

from app.config import Settings, get_settings
from app.errors import APIError

Scope = Literal["read_sync", "admin_rw"]


def _extract_token(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    x_meday_token: str | None = Header(default=None, alias="X-MeDay-Token"),
) -> str:
    if authorization:
        parts = authorization.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return authorization.strip()
    if x_api_key:
        return x_api_key.strip()
    if x_meday_token:
        return x_meday_token.strip()
    return ""


def _resolve_scope(token: str, settings: Settings) -> Scope | None:
    if not token:
        return None
    if settings.agent_token and secrets.compare_digest(token, settings.agent_token):
        return "admin_rw"
    if settings.app_token and secrets.compare_digest(token, settings.app_token):
        return "read_sync"
    return None


def require_read_sync(
    token: str = Depends(_extract_token),
    settings: Settings = Depends(get_settings),
) -> Scope:
    if not settings.app_token and not settings.agent_token:
        raise APIError(500, "SERVER_MISCONFIGURED", "服务端未配置 APP_TOKEN / AGENT_TOKEN")
    scope = _resolve_scope(token, settings)
    if scope is None:
        raise APIError(401, "UNAUTHORIZED", "缺少或无效的访问 Token")
    return scope


def require_admin_rw(
    token: str = Depends(_extract_token),
    settings: Settings = Depends(get_settings),
) -> Scope:
    scope = require_read_sync(token=token, settings=settings)
    if scope != "admin_rw":
        raise APIError(403, "FORBIDDEN", "当前 Token 仅限只读与触发同步，请使用 AGENT_TOKEN 执行写入操作")
    return scope
