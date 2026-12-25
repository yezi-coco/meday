#!/usr/bin/env python3
"""Interactive Garmin Connect CN token re-authentication inside container or host.

Usage (inside running container):
  docker exec -it meday-api python scripts/garmin_reauth.py
"""
from __future__ import annotations

import getpass
import os
import sys

from app.services.garmin_service import skip_dead_cn_strategies


def main() -> int:
    token_dir = os.path.expanduser(os.path.expandvars(os.getenv("GARMINTOKENS", "/data/garmin_tokens")))
    is_cn = os.getenv("GARMIN_IS_CN", "1").strip() not in ("0", "false", "False", "")
    os.makedirs(token_dir, exist_ok=True)

    email = input("Garmin 账号（邮箱/手机号）: ").strip()
    password = getpass.getpass("Garmin 密码: ")
    if not email or not password:
        print("账号或密码不能为空", file=sys.stderr)
        return 1

    from garminconnect import Garmin

    client = Garmin(email=email, password=password, is_cn=is_cn)
    if is_cn:
        skip_dead_cn_strategies(client.client)
    client.login()
    client.garth.dump(token_dir)
    print(f"[OK] Token 已保存至 {token_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
