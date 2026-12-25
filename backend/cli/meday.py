#!/usr/bin/env python3
"""MeDay lightweight zero-dependency CLI (Python 3 stdlib only).

Environment variables:
  MEDAY_API_URL      Default: http://127.0.0.1:8000
  MEDAY_AGENT_TOKEN  Required for all /api/v1/* endpoints

Designed for token-efficient AI agent usage (Scheme A: Draft -> Patch -> Commit).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def _api_request(method: str, path: str, body: dict | list | None = None, *, base_url: str, token: str) -> dict:
    url = base_url.rstrip("/") + path
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            err = json.loads(raw)
        except Exception:
            err = {"ok": False, "error": raw or str(exc), "code": f"HTTP_{exc.code}"}
        return err
    except urllib.error.URLError as exc:
        return {"ok": False, "error": f"连接失败: {exc.reason}", "code": "NETWORK_ERROR"}


def _parse_quick_foods(spec: str) -> list[dict]:
    """Parse '悦鲜活牛奶:100,猕猴桃:80' or '肯德基蛋挞:1份' into FoodInput dicts."""
    items: list[dict] = []
    for chunk in spec.replace("，", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" in chunk:
            name, qty_raw = chunk.split(":", 1)
        elif "：" in chunk:
            name, qty_raw = chunk.split("：", 1)
        else:
            name, qty_raw = chunk, "100"
        name = name.strip()
        qty_s = qty_raw.strip().lower().replace("ml", "").replace("g", "").replace("克", "").replace("份", "").strip()
        try:
            grams = float(qty_s)
        except ValueError:
            grams = 1.0
        items.append({"name": name, "grams": grams})
    return items


def _fmt_preview(data: dict) -> str:
    if data.get("committed"):
        cm = data.get("commit", {})
        tb = cm.get("today_budget")
        lines = [f"[已直写] {cm.get('committed_meals', 0)} 餐"]
        for m in cm.get("meals", []):
            lines.append(f"- {m['date']} {m['label']}: {m['kcal']:.0f} kcal ({m['food_count']} 项)")
        if tb:
            lines.append(
                f"今日累计: {tb['intake_kcal']:.0f} / {tb['target_kcal']:.0f} kcal "
                f"({tb['percent']:.0f}%，剩余 {tb['remaining_kcal']:.0f})"
            )
        return "\n".join(lines)

    lines = [
        f"draft_id={data.get('draft_id')} | all_matched={data.get('all_matched')} | "
        f"unmatched={data.get('unmatched', [])}"
    ]
    for m in data.get("meals", []):
        lines.append(
            f"\n[{m['date']} {m['label']}] 估算 {m['kcal']:.0f} kcal "
            f"(C{m['carb_g']:.0f}/P{m['protein_g']:.0f}/F{m['fat_g']:.0f})"
        )
        for f in m.get("foods", []):
            if f["matched"]:
                lines.append(f"  - {f['name']} {f['grams']:.0f}g -> {f['kcal']:.0f} kcal ({f['source']})")
            else:
                lines.append(f"  - [未命中] {f['raw_name']} {f['grams']:.0f}g -> 需联网补录")
    return "\n".join(lines)


def _fmt_commit(data: dict) -> str:
    lines = [f"[已提交] draft_id={data.get('draft_id')} | 共 {data.get('committed_meals', 0)} 餐"]
    if data.get("saved_to_library"):
        lines.append(f"已同步入库: {', '.join(data['saved_to_library'])}")
    lines.append(f"涉及日期: {', '.join(data.get('affected_dates', []))}")
    tb = data.get("today_budget")
    if tb:
        lines.append(
            f"今日累计: {tb['intake_kcal']:.0f} / {tb['target_kcal']:.0f} kcal "
            f"({tb['percent']:.0f}%，剩余 {tb['remaining_kcal']:.0f})"
        )
    return "\n".join(lines)


def _fmt_meals(data: dict) -> str:
    meals = data.get("meals", [])
    if not meals:
        return f"{data.get('date')}: 暂无餐食记录"
    lines = [f"日期: {data.get('date')}"]
    for m in meals:
        mp = m.get("macro_pct", {})
        lines.append(
            f"[{m['label']}] {m['kcal']:.0f} kcal "
            f"(C{m['carb_g']:.0f}g/{mp.get('carb', 0)}% "
            f"P{m['protein_g']:.0f}g/{mp.get('protein', 0)}% "
            f"F{m['fat_g']:.0f}g/{mp.get('fat', 0)}%)"
        )
        for f in m.get("foods", []):
            lines.append(f"  #{f['id']} {f['name']} {f['grams']:.0f}g = {f['kcal']:.0f} kcal")
    return "\n".join(lines)


def _fmt_context(data: dict) -> str:
    s = data.get("summary", {})
    p = data.get("profile", {}).get("today_effective", {})
    w = data.get("workouts", {})
    lines = [
        f"复盘窗口: 近 {data.get('window_days')} 天 | 生成于 {data.get('generated_at')}",
        f"当前目标: {p.get('kcal', 0):.0f} kcal (C{p.get('carb_g', 0):.0f}/P{p.get('protein_g', 0):.0f}/F{p.get('fat_g', 0):.0f}g)",
        f"完整日: {s.get('complete_days')} 天 | 缺餐日: {s.get('unusable_days')}",
        f"日均摄入: {s.get('avg_intake_kcal', 0):.0f} | 日均消耗: {s.get('avg_burn_kcal', 0):.0f} | "
        f"日均盈亏: {s.get('avg_net_kcal', 0):+.0f} | 累计盈亏: {s.get('total_net_kcal', 0):+.0f}",
        f"折算掉秤: {s.get('estimated_fat_loss_kg', 0):+.2f} kg | 实测体重变化: {s.get('actual_weight_delta_kg')} kg",
        f"训练汇总: {w.get('count', 0)} 次 | {w.get('total_kcal', 0):.0f} kcal | ACWR: {(w.get('acwr') or {}).get('value')}",
        "每日明细 (日期 | 摄入/消耗 | 状态 | C/P/F | 体重):",
    ]
    for d in data.get("days", []):
        mg = d.get("macros_g", {})
        wk = f"{d['weight_kg']:.2f}" if d.get("weight_kg") is not None else "—"
        tag = "缺餐" if d.get("is_unusable") else ("进行中" if d.get("is_partial") else d.get("heat_state"))
        lines.append(
            f"  {d['date']} | {d['intake_kcal']:.0f}/{d['burn_kcal']:.0f} | {tag} | "
            f"{mg.get('carb', 0):.0f}/{mg.get('protein', 0):.0f}/{mg.get('fat', 0):.0f} | {wk}"
        )
    return "\n".join(lines)


def _fmt_library(data: dict) -> str:
    items = data.get("items", [])
    if not items:
        return "未找到匹配的食物库条目"
    lines = [f"共 {data.get('count', len(items))} 条:"]
    for i in items:
        lines.append(
            f"  #{i['id']} [{i['category']}] {i['name']} | "
            f"{i['kcal']:.0f} kcal (C{i['carb']:.1f}/P{i['protein']:.1f}/F{i['fat']:.1f})"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="meday", description="MeDay lightweight CLI")
    p.add_argument("--raw-json", action="store_true", help="Output raw JSON response")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health", help="Check backend health")

    sp = sub.add_parser("preview", help="Batch preview meals and create draft")
    sp.add_argument("--json", dest="json_body", required=True, help="JSON payload with entries[]")
    sp.add_argument("--auto-commit", action="store_true", help="Auto commit if single meal and all matched")

    sp = sub.add_parser("patch", help="Patch unmatched items in a draft")
    sp.add_argument("draft_id")
    sp.add_argument("--json", dest="json_body", required=True, help="JSON array of patch items")
    sp.add_argument("--save-lib", action="store_true", help="Also save patched per-100g items to food library on commit")

    sp = sub.add_parser("commit", help="Commit a draft atomically")
    sp.add_argument("draft_id")

    sp = sub.add_parser("add", help="Quick add single meal (auto commit if all matched)")
    sp.add_argument("--date", default="today")
    sp.add_argument("--type", required=True)
    sp.add_argument("--auto", action="store_true", help="Auto commit if every food matched library/rules")
    sp.add_argument("foods", help="Comma-separated items, e.g. '悦鲜活牛奶:100,猕猴桃:80'")

    sp = sub.add_parser("meals", help="List meals for a date")
    sp.add_argument("--date", default="today")
    sp.add_argument("--type", default=None)

    sp = sub.add_parser("set", help="Update food grams by food_id")
    sp.add_argument("food_id", type=int)
    sp.add_argument("grams", type=float)

    sp = sub.add_parser("rm", help="Delete food item by food_id")
    sp.add_argument("food_id", type=int)

    sp = sub.add_parser("weight", help="Record weight (supports --raw to subtract 0.2 kg)")
    sp.add_argument("kg", type=float)
    sp.add_argument("--date", default="today")
    sp.add_argument("--time", default="08:00")
    sp.add_argument("--raw", action="store_true", help="Clothed weight reading (auto -0.2 kg)")

    sp = sub.add_parser("lib", help="Search food library")
    sp.add_argument("--q", default=None)
    sp.add_argument("--category", default=None)

    sp = sub.add_parser("lib-add", help="Add or update a food library item")
    sp.add_argument("--json", dest="json_body", required=True)
    sp.add_argument("--kj", type=float, default=None, help="Convert energy kJ -> kcal (÷4.184)")

    sp = sub.add_parser("context", help="Fetch compact AI review context")
    sp.add_argument("--days", type=int, default=14)

    sp = sub.add_parser("profile", help="Get or update nutrition targets")
    sp.add_argument("--kcal", type=float, default=None)
    sp.add_argument("--carb", type=float, default=None)
    sp.add_argument("--protein", type=float, default=None)
    sp.add_argument("--fat", type=float, default=None)
    sp.add_argument("--effective", default=None, help="Effective date YYYY-MM-DD")
    sp.add_argument("--note", default="")

    sp = sub.add_parser("sync", help="Trigger Garmin sync")
    sp.add_argument("--days", type=int, default=None)
    return p


def main(argv: list[str] | None = None, *, base_url: str | None = None, token: str | None = None) -> int:
    args = build_parser().parse_args(argv)
    url = base_url if base_url is not None else os.getenv("MEDAY_API_URL", "http://127.0.0.1:8000")
    tok = token if token is not None else os.getenv("MEDAY_AGENT_TOKEN", "")

    cmd = args.cmd
    formatter = None

    if cmd == "health":
        resp = _api_request("GET", "/health", base_url=url, token=tok)
    elif cmd == "preview":
        payload = json.loads(args.json_body)
        qs = "?commit_if_matched=true" if args.auto_commit else ""
        resp = _api_request("POST", f"/api/v1/meals/preview{qs}", payload, base_url=url, token=tok)
        formatter = _fmt_preview
    elif cmd == "patch":
        items = json.loads(args.json_body)
        if isinstance(items, dict):
            items = [items]
        resp = _api_request(
            "PATCH",
            f"/api/v1/meals/drafts/{urllib.parse.quote(args.draft_id)}",
            {"items": items, "save_to_library": args.save_lib},
            base_url=url,
            token=tok,
        )
        formatter = _fmt_preview
    elif cmd == "commit":
        resp = _api_request(
            "POST",
            f"/api/v1/meals/drafts/{urllib.parse.quote(args.draft_id)}/commit",
            base_url=url,
            token=tok,
        )
        formatter = _fmt_commit
    elif cmd == "add":
        foods = _parse_quick_foods(args.foods)
        qs = "?commit_if_matched=true" if args.auto else ""
        resp = _api_request(
            "POST",
            f"/api/v1/meals/preview{qs}",
            {"entries": [{"dates": [args.date], "type": args.type, "foods": foods}]},
            base_url=url,
            token=tok,
        )
        formatter = _fmt_preview
    elif cmd == "meals":
        params = {"date": args.date}
        if args.type:
            params["type"] = args.type
        resp = _api_request("GET", f"/api/v1/meals?{urllib.parse.urlencode(params)}", base_url=url, token=tok)
        formatter = _fmt_meals
    elif cmd == "set":
        resp = _api_request("PATCH", f"/api/v1/foods/{args.food_id}", {"grams": args.grams}, base_url=url, token=tok)
    elif cmd == "rm":
        resp = _api_request("DELETE", f"/api/v1/foods/{args.food_id}", base_url=url, token=tok)
    elif cmd == "weight":
        resp = _api_request(
            "POST",
            "/api/v1/weights",
            {"date": args.date, "kg": args.kg, "time": args.time, "raw_clothed": args.raw},
            base_url=url,
            token=tok,
        )
    elif cmd == "lib":
        params: dict[str, str] = {}
        if args.q:
            params["q"] = args.q
        if args.category:
            params["category"] = args.category
        qs = f"?{urllib.parse.urlencode(params)}" if params else ""
        resp = _api_request("GET", f"/api/v1/library{qs}", base_url=url, token=tok)
        formatter = _fmt_library
    elif cmd == "lib-add":
        payload = json.loads(args.json_body)
        if args.kj is not None:
            payload["energy_kj"] = args.kj
        resp = _api_request("POST", "/api/v1/library", payload, base_url=url, token=tok)
    elif cmd == "context":
        resp = _api_request("GET", f"/api/v1/ai/context?days={args.days}", base_url=url, token=tok)
        formatter = _fmt_context
    elif cmd == "profile":
        body: dict[str, Any] = {}
        if args.kcal is not None:
            body["kcal"] = args.kcal
        if args.carb is not None:
            body["carb_g"] = args.carb
        if args.protein is not None:
            body["protein_g"] = args.protein
        if args.fat is not None:
            body["fat_g"] = args.fat
        if args.effective:
            body["effective_date"] = args.effective
        if args.note:
            body["note"] = args.note
        if body:
            resp = _api_request("PATCH", "/api/v1/profile", body, base_url=url, token=tok)
        else:
            resp = _api_request("GET", "/api/v1/profile", base_url=url, token=tok)
    elif cmd == "sync":
        qs = f"?days={args.days}" if args.days else ""
        resp = _api_request("POST", f"/api/v1/garmin/sync{qs}", base_url=url, token=tok)
    else:
        print(f"未知命令: {cmd}", file=sys.stderr)
        return 2

    if not resp.get("ok"):
        print(f"[ERR] {resp.get('code', 'ERROR')}: {resp.get('error', resp)}", file=sys.stderr)
        return 1

    if args.raw_json or formatter is None:
        print(json.dumps(resp.get("data"), ensure_ascii=False, indent=2))
    else:
        print(formatter(resp.get("data", {})))
    return 0


if __name__ == "__main__":
    sys.exit(main())
