#!/usr/bin/env python3
"""Garmin Connect → JSON 桥（给 HealthData.app 调用）

为什么不把 OAuth 逻辑搬进 Swift：
佳明中国区只走「移动端 SSO → DI token → diauth.garmin.cn 换票」这条路，
还要 curl_cffi 浏览器指纹 + native Android 头，且 refresh token 需要定期续期。
这套流程已经在本机的 garmin-mcp 里跑通了，用同一个解释器、同一份 token 直接复用，
比在 Swift 里重写一遍可靠得多。

用法（两种模式）：
  garmin_bridge.py --days 14                        # 窗口汇总（每日 + 训练列表 + 体重 + 负荷）
  garmin_bridge.py --activity-id 658338320          # 单次训练明细（心率曲线/每公里/心率区间/负荷）

汇总输出（stdout，单个 JSON 对象）：
  {"ok": true, "user": "…", "syncedAt": "…",
   "days": [{"date":"2026-11-08","totalKcal":1385,"activeKcal":3,
             "steps":1164,"restingHr":42,"sleepSeconds":30120}],
   "activities": [{"id":659066382,"name":"步行","type":"walking",
                   "start":"2026-11-05T19:00:30","distanceM":2883.4,
                   "durationS":3000,"kcal":342,"avgHr":131,"maxHr":146,
                   "movingS":2934,"tempC":28.0,"load":66.9,"teLabel":"AEROBIC_BASE"}],
   "weighIns": [{"date":"2026-11-08","kg":65.05}],
   "acwr": {"value":1.98,"acute7":276.7,"chronicWeekly":140.6,"coverageDays":20}}

明细输出：
  {"ok": true, "activityId": 658338320,
   "summary": {"movingS":2256.9,"elapsedS":2284.1,"te":5.0,"teAnaerobic":0.0,
               "teLabel":"TEMPO","load":140.1,"tempC":27.5,
               "avgHr":148,"maxHr":174,"kcal":320,"distanceM":4957.2,"bodyBatteryDelta":-14},
   "hrStep": 15, "hr": [67, 92, …],                       # 等间隔重采样（秒）
   "kmSplits": [{"km":1,"seconds":536,"avgHr":123}],
   "zones": [{"zone":1,"secs":227.0,"low":120}]}

失败：{"ok": false, "error": "…"}
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

#: garmin.cn 上 mobile.integration.* 那两条策略是死路（域名不解析），
#: 必须先跳过，否则只会等到反 WAF 延时后失败（与 garmin-mcp 的 cn_auth_patch 同源）
DEAD_CN_STRATEGIES = frozenset({"mobile+cffi", "mobile+requests"})

#: ACWR 用的慢速窗口（天）：惯例是 28 天平均周负荷
CHRONIC_DAYS = 28


def skip_dead_cn_strategies(client) -> None:
    skip = getattr(client, "skip_strategies", None)
    if skip is None:
        return
    if isinstance(skip, (set, frozenset)):
        client.skip_strategies = set(skip) | set(DEAD_CN_STRATEGIES)
    else:
        client.skip_strategies = set(DEAD_CN_STRATEGIES)


def _num(value, default=0.0):
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value, default=0):
    return int(round(_num(value, default)))


# MARK: 明细解析


def _descriptor_indexes(detail: dict) -> dict:
    out = {}
    for i, m in enumerate(detail.get("metricDescriptors") or []):
        key = m.get("key")
        if key:
            out[key] = i
    return out


def _metric_rows(detail: dict) -> list[dict]:
    """把 detailsDTO 的「下标数组」翻译成字段字典（只取画图需要的几列）"""
    idx = _descriptor_indexes(detail)
    keys = ("sumDuration", "sumDistance", "directHeartRate")
    rows = []
    for row in detail.get("activityDetailMetrics") or []:
        m = row.get("metrics") or []
        rows.append({k: (m[idx[k]] if idx.get(k) is not None and idx[k] < len(m) else None)
                     for k in keys})
    return rows


def _hr_series(rows: list[dict], elapsed: float) -> tuple[int, list[int]]:
    """心率重采样成等间隔序列（图表按固定 step 画，不等间隔会拉歪横轴）

    原始采样约 2 秒一个点、且前几十秒常为 0/None（手表还没测到），
    这里先过滤无效值，再按 ~130 个点线性插值。
    """
    pts = []
    for r in rows:
        bpm = _num(r.get("directHeartRate"))
        if bpm >= 30:
            pts.append((_num(r.get("sumDuration")), bpm))
    if len(pts) < 5 or elapsed <= 0:
        return 0, []

    step = int(max(5, min(60, round(elapsed / 130 / 5) * 5)))
    series: list[int] = []
    j = 0
    t = 0.0
    while t <= elapsed + 1e-6:
        while j + 1 < len(pts) and pts[j + 1][0] <= t:
            j += 1
        if pts[j][0] >= t or j + 1 >= len(pts):
            v = pts[j][1]
        else:
            t0, v0 = pts[j]
            t1, v1 = pts[j + 1]
            v = v0 if t1 <= t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        series.append(int(round(v)))
        t += step
    return step, series


def _km_splits(rows: list[dict]) -> list[dict]:
    """每公里配速：用累计距离/累计时间的流自己切段

    比 lapDTOs 可靠——自动计圈可能关着（一次 2.9 km 的走路只有 1 个 lap），
    跑步机的 lap 又是手动计圈，跟「每公里」不是一回事。
    """
    pts = []
    for r in rows:
        d = _num(r.get("sumDistance"))
        if d > 0:
            pts.append((_num(r.get("sumDuration")), d, _num(r.get("directHeartRate"))))
    if len(pts) < 2:
        return []
    total = pts[-1][1]
    if total < 1000:
        return []

    def time_at(target: float):
        prev = pts[0]
        if target <= pts[0][1]:
            return prev[0]
        for cur in pts[1:]:
            if cur[1] >= target:
                span = cur[1] - prev[1]
                return cur[0] if span <= 0 else prev[0] + (cur[0] - prev[0]) * (target - prev[1]) / span
            prev = cur
        return None

    splits = []
    km = 1
    while km * 1000.0 <= total - 30:  # 最后不足 30 米的尾巴不算一段
        t_end = time_at(km * 1000.0)
        t_start = time_at((km - 1) * 1000.0) if km > 1 else pts[0][0]
        if t_end is None or t_start is None or t_end <= t_start:
            break
        hrs = [h for (t, _d, h) in pts if t_start <= t <= t_end and h >= 30]
        splits.append(
            {
                "km": km,
                "seconds": int(round(t_end - t_start)),
                "avgHr": int(round(sum(hrs) / len(hrs))) if hrs else 0,
            }
        )
        km += 1
    return splits


def _acwr(loads: list[dict], today: dt.date) -> dict:
    """急性:慢性 负荷比 = 近 7 天总负荷 / 28 天平均周负荷"""
    dated = []
    for row in loads:
        raw = (row.get("startLocal") or "")[:10]
        try:
            day = dt.date.fromisoformat(raw)
        except ValueError:
            continue
        dated.append((day, _num(row.get("activityTrainingLoad"))))
    if not dated:
        return {"value": None, "acute7": 0.0, "chronicWeekly": 0.0, "coverageDays": 0}

    acute = sum(v for d, v in dated if (today - d).days < 7)
    chronic_total = sum(v for d, v in dated if (today - d).days < CHRONIC_DAYS)
    weekly = chronic_total / (CHRONIC_DAYS / 7.0)
    coverage = (today - min(d for d, _ in dated)).days + 1
    return {
        "value": round(acute / weekly, 2) if weekly > 0 else None,
        "acute7": round(acute, 1),
        "chronicWeekly": round(weekly, 1),
        "coverageDays": coverage,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14, help="回看天数（含今天）")
    ap.add_argument("--activity-id", type=int, default=0, help="只取这一次训练的明细")
    ap.add_argument("--token-path", default=None)
    ap.add_argument("--is-cn", default="1")
    ap.add_argument("--with-weigh-ins", default="1")
    args = ap.parse_args()

    # 库里的 print / 进度条不许混进 JSON
    real_stdout = sys.stdout
    sys.stdout = sys.stderr

    days = max(1, min(args.days, 90))
    is_cn = str(args.is_cn).strip() not in ("0", "false", "False", "")
    token_path = args.token_path or os.getenv("GARMINTOKENS") or "~/.garminconnect"
    token_path = os.path.expanduser(os.path.expandvars(token_path))

    today = dt.date.today()
    start = today - dt.timedelta(days=days - 1)

    try:
        from garminconnect import Garmin

        client = Garmin(is_cn=is_cn)
        if is_cn:
            skip_dead_cn_strategies(client.client)
        client.login(token_path)

        if args.activity_id:
            result = detail_payload(client, args.activity_id)
        else:
            result = summary_payload(
                client, start, today, days,
                with_weigh_ins=str(args.with_weigh_ins).strip() not in ("0", "false", "False", ""),
            )

        json.dump(result, real_stdout, ensure_ascii=False)
        real_stdout.write("\n")
        return 0

    except Exception as exc:  # 登录失败等：结构化返回，让 app 显示人话
        payload = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "hint": "token 可能过期：运行 garmin-mcp-auth --force-reauth 重新登录",
        }
        json.dump(payload, real_stdout, ensure_ascii=False)
        real_stdout.write("\n")
        return 1


# MARK: 窗口汇总


def summary_payload(client, start: dt.date, today: dt.date, days: int, with_weigh_ins: bool) -> dict:
    result = {
        "ok": True,
        "user": "",
        "syncedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "days": [],
        "activities": [],
        "weighIns": [],
        "acwr": {"value": None, "acute7": 0.0, "chronicWeekly": 0.0, "coverageDays": 0},
    }

    try:
        result["user"] = client.get_full_name() or ""
    except Exception:
        pass

    # 逐日汇总：步数 / 总消耗 / 活动消耗 / 静息心率 / 睡眠秒数
    for i in range(days):
        day = start + dt.timedelta(days=i)
        key = day.isoformat()
        try:
            s = client.get_stats(key) or {}
        except Exception as exc:  # 单日失败不拖垮整次同步
            print(f"[warn] stats {key}: {exc}", file=sys.stderr)
            continue
        if not s:
            continue
        result["days"].append(
            {
                "date": key,
                "totalKcal": _int(s.get("totalKilocalories")),
                "activeKcal": _int(s.get("activeKilocalories")),
                "steps": _int(s.get("totalSteps")),
                "restingHr": _int(s.get("restingHeartRate")),
                "sleepSeconds": _int(s.get("sleepingSeconds")),
            }
        )

    # 训练负荷（一次请求拿到整个窗口 → 单次训练的负荷 + ACWR 都靠它）
    load_by_id: dict[int, dict] = {}
    loads: list[dict] = []
    try:
        loads = client.get_training_load_activities(
            (today - dt.timedelta(days=CHRONIC_DAYS - 1)).isoformat(), today.isoformat()
        ) or []
        for row in loads:
            load_by_id[int(row.get("activityId") or 0)] = row
        result["acwr"] = _acwr(loads, today)
    except Exception as exc:
        print(f"[warn] training load: {exc}", file=sys.stderr)

    # 训练记录
    try:
        acts = client.get_activities_by_date(start.isoformat(), today.isoformat()) or []
    except Exception as exc:
        print(f"[warn] activities: {exc}", file=sys.stderr)
        acts = []
    for a in acts:
        aid = int(a.get("activityId") or 0)
        meta = load_by_id.get(aid) or {}
        result["activities"].append(
            {
                "id": aid,
                "name": a.get("activityName") or "训练",
                "type": (a.get("activityType") or {}).get("typeKey") or "",
                "start": (a.get("startTimeLocal") or "").replace(" ", "T"),
                "distanceM": round(_num(a.get("distance")), 1),
                "durationS": _int(a.get("duration") or a.get("movingDuration")),
                "kcal": _num(a.get("calories")),
                "avgHr": _int(a.get("averageHR")),
                "maxHr": _int(a.get("maxHR")),
                "movingS": _int(a.get("movingDuration")),
                "tempC": round(_num(a.get("averageTemperature")), 1),
                "load": round(_num(meta.get("activityTrainingLoad")), 1),
                "teLabel": meta.get("trainingEffectLabel") or "",
            }
        )

    # 体重（佳明秤或手动录入）
    if with_weigh_ins:
        try:
            w = client.get_weigh_ins(start.isoformat(), today.isoformat()) or {}
            for row in w.get("dateWeightList") or []:
                grams = _num(row.get("weight"))
                date = row.get("calendarDate") or ""
                if grams <= 0 or not date:
                    continue
                result["weighIns"].append({"date": date, "kg": round(grams / 1000.0, 2)})
        except Exception as exc:
            print(f"[warn] weighIns: {exc}", file=sys.stderr)

    return result


# MARK: 单次训练明细


def detail_payload(client, activity_id: int) -> dict:
    d = client.get_activity(activity_id) or {}
    s = d.get("summaryDTO") or {}

    summary = {
        "movingS": _int(s.get("movingDuration")),
        "elapsedS": _int(s.get("elapsedDuration") or s.get("duration")),
        "te": round(_num(s.get("trainingEffect")), 1),
        "teAnaerobic": round(_num(s.get("anaerobicTrainingEffect")), 1),
        "teLabel": s.get("trainingEffectLabel") or "",
        "load": round(_num(s.get("activityTrainingLoad")), 1),
        "tempC": round(_num(s.get("averageTemperature")), 1),
        "avgHr": _int(s.get("averageHR")),
        "maxHr": _int(s.get("maxHR")),
        "kcal": _int(s.get("calories")),
        "distanceM": round(_num(s.get("distance")), 1),
        "bodyBatteryDelta": _int(s.get("differenceBodyBattery")),
    }

    hr_step, hr = 0, []
    km_splits: list[dict] = []
    try:
        detail = client.get_activity_details(activity_id, maxchart=2000, maxpoly=1000) or {}
        rows = _metric_rows(detail)
        if rows:
            elapsed = summary["elapsedS"] or _num(rows[-1].get("sumDuration"))
            hr_step, hr = _hr_series(rows, elapsed)
            km_splits = _km_splits(rows)
    except Exception as exc:
        print(f"[warn] details {activity_id}: {exc}", file=sys.stderr)

    zones = []
    try:
        for z in client.get_activity_hr_in_timezones(activity_id) or []:
            zones.append(
                {
                    "zone": _int(z.get("zoneNumber")),
                    "secs": round(_num(z.get("secsInZone")), 1),
                    "low": _int(z.get("zoneLowBoundary")),
                }
            )
    except Exception as exc:
        print(f"[warn] zones {activity_id}: {exc}", file=sys.stderr)

    return {
        "ok": True,
        "activityId": activity_id,
        "summary": summary,
        "hrStep": hr_step,
        "hr": hr,
        "kmSplits": km_splits,
        "zones": zones,
    }


if __name__ == "__main__":
    sys.exit(main())
