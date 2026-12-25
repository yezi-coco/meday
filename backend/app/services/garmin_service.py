from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import APIError
from app.models.metrics import DailyLog
from app.models.workout import GarminSyncState, Workout
from app.services.nutrition_calc import WORKOUT_TYPE_NAMES, garmin_burn_kcal, map_workout_type
from app.services.weight_service import upsert_weight
from app.time_utils import SHANGHAI_TZ, ensure_aware_shanghai, now_shanghai, today_shanghai

logger = logging.getLogger(__name__)

# garmin.cn mobile.integration.* strategies are dead routes; skip to avoid WAF timeouts.
DEAD_CN_STRATEGIES = frozenset({"mobile+cffi", "mobile+requests"})
CHRONIC_DAYS = 28
GARMIN_LOCK_ID = 88765001

_local_sync_lock = asyncio.Lock()


def skip_dead_cn_strategies(client) -> None:
    skip = getattr(client, "skip_strategies", None)
    if skip is None:
        return
    if isinstance(skip, (set, frozenset)):
        client.skip_strategies = set(skip) | set(DEAD_CN_STRATEGIES)
    else:
        client.skip_strategies = set(DEAD_CN_STRATEGIES)


def _num(value, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value, default: int = 0) -> int:
    return int(round(_num(value, default)))


def _descriptor_indexes(detail: dict) -> dict[str, int]:
    return {m["key"]: i for i, m in enumerate(detail.get("metricDescriptors") or []) if m.get("key")}


def _metric_rows(detail: dict) -> list[dict]:
    idx = _descriptor_indexes(detail)
    keys = ("sumDuration", "sumDistance", "directHeartRate")
    rows = []
    for row in detail.get("activityDetailMetrics") or []:
        m = row.get("metrics") or []
        rows.append({k: (m[idx[k]] if idx.get(k) is not None and idx[k] < len(m) else None) for k in keys})
    return rows


def _hr_series(rows: list[dict], elapsed: float) -> tuple[int, list[int]]:
    pts = [(_num(r.get("sumDuration")), _num(r.get("directHeartRate"))) for r in rows if _num(r.get("directHeartRate")) >= 30]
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
    pts = [(_num(r.get("sumDuration")), _num(r.get("sumDistance")), _num(r.get("directHeartRate"))) for r in rows if _num(r.get("sumDistance")) > 0]
    if len(pts) < 2 or pts[-1][1] < 1000:
        return []
    total = pts[-1][1]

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
    while km * 1000.0 <= total - 30:
        t_end = time_at(km * 1000.0)
        t_start = time_at((km - 1) * 1000.0) if km > 1 else pts[0][0]
        if t_end is None or t_start is None or t_end <= t_start:
            break
        hrs = [h for (t, _d, h) in pts if t_start <= t <= t_end and h >= 30]
        splits.append({
            "km": km,
            "seconds": int(round(t_end - t_start)),
            "avg_hr": int(round(sum(hrs) / len(hrs))) if hrs else 0,
        })
        km += 1
    return splits


def _acwr(loads: list[dict], today: dt.date) -> dict:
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


def _login_garmin(token_dir: str, is_cn: bool):
    from garminconnect import Garmin

    resolved = os.path.expanduser(os.path.expandvars(token_dir))
    if not os.path.isdir(resolved):
        raise FileNotFoundError(f"Garmin token 目录不存在: {resolved}")
    client = Garmin(is_cn=is_cn)
    if is_cn:
        skip_dead_cn_strategies(client.client)
    client.login(resolved)
    return client


def _fetch_summary_sync(days: int, token_dir: str, is_cn: bool) -> dict:
    client = _login_garmin(token_dir, is_cn)
    today = today_shanghai()
    start = today - dt.timedelta(days=days - 1)
    result = {
        "user": "",
        "days": [],
        "activities": [],
        "weighIns": [],
        "acwr": {"value": None, "acute7": 0.0, "chronicWeekly": 0.0, "coverageDays": 0},
    }
    try:
        result["user"] = client.get_full_name() or ""
    except Exception:
        pass

    for i in range(days):
        day = start + dt.timedelta(days=i)
        key = day.isoformat()
        try:
            s = client.get_stats(key) or {}
        except Exception as exc:
            logger.warning("garmin stats %s failed: %s", key, exc)
            continue
        if s:
            result["days"].append({
                "date": key,
                "activeKcal": _int(s.get("activeKilocalories")),
                "steps": _int(s.get("totalSteps")),
                "restingHr": _int(s.get("restingHeartRate")),
                "sleepSeconds": _int(s.get("sleepingSeconds")),
            })

    load_by_id: dict[int, dict] = {}
    try:
        loads = client.get_training_load_activities(
            (today - dt.timedelta(days=CHRONIC_DAYS - 1)).isoformat(), today.isoformat()
        ) or []
        for row in loads:
            load_by_id[int(row.get("activityId") or 0)] = row
        result["acwr"] = _acwr(loads, today)
    except Exception as exc:
        logger.warning("garmin training load failed: %s", exc)

    try:
        acts = client.get_activities_by_date(start.isoformat(), today.isoformat()) or []
    except Exception as exc:
        logger.warning("garmin activities failed: %s", exc)
        acts = []
    for a in acts:
        aid = int(a.get("activityId") or 0)
        meta = load_by_id.get(aid) or {}
        result["activities"].append({
            "id": aid,
            "name": a.get("activityName") or "训练",
            "type": (a.get("activityType") or {}).get("typeKey") or "",
            "start": (a.get("startTimeLocal") or "").replace(" ", "T"),
            "distanceM": round(_num(a.get("distance")), 1),
            "durationS": _int(a.get("duration") or a.get("movingDuration")),
            "movingS": _int(a.get("movingDuration")),
            "kcal": round(_num(a.get("calories")), 2),
            "avgHr": _int(a.get("averageHR")),
            "maxHr": _int(a.get("maxHR")),
            "load": round(_num(meta.get("activityTrainingLoad")), 1),
            "teLabel": meta.get("trainingEffectLabel") or "",
        })

    try:
        w = client.get_weigh_ins(start.isoformat(), today.isoformat()) or {}
        for row in w.get("dateWeightList") or []:
            grams = _num(row.get("weight"))
            date_s = row.get("calendarDate") or ""
            if grams > 0 and date_s:
                result["weighIns"].append({"date": date_s, "kg": round(grams / 1000.0, 2)})
    except Exception as exc:
        logger.warning("garmin weighIns failed: %s", exc)

    return result


def _fetch_detail_sync(activity_id: int, token_dir: str, is_cn: bool) -> dict:
    client = _login_garmin(token_dir, is_cn)
    d = client.get_activity(activity_id) or {}
    s = d.get("summaryDTO") or {}
    bb_delta = _int(s.get("differenceBodyBattery"))
    recovery_score = max(35, min(95, 100 + bb_delta * 2))
    summary = {
        "moving_s": _int(s.get("movingDuration")),
        "elapsed_s": _int(s.get("elapsedDuration") or s.get("duration")),
        "te": round(_num(s.get("trainingEffect")), 1),
        "te_anaerobic": round(_num(s.get("anaerobicTrainingEffect")), 1),
        "te_label": s.get("trainingEffectLabel") or "",
        "load": round(_num(s.get("activityTrainingLoad")), 1),
        "temp_c": round(_num(s.get("averageTemperature")), 1),
        "avg_hr": _int(s.get("averageHR")),
        "max_hr": _int(s.get("maxHR")),
        "kcal": _int(s.get("calories")),
        "distance_m": round(_num(s.get("distance")), 1),
        "body_battery_delta": bb_delta,
        "recovery_score": recovery_score,
    }

    hr_step, hr = 0, []
    km_splits: list[dict] = []
    try:
        detail = client.get_activity_details(activity_id, maxchart=2000, maxpoly=1000) or {}
        rows = _metric_rows(detail)
        if rows:
            elapsed = summary["elapsed_s"] or _num(rows[-1].get("sumDuration"))
            hr_step, hr = _hr_series(rows, elapsed)
            km_splits = _km_splits(rows)
    except Exception as exc:
        logger.warning("garmin activity details %s failed: %s", activity_id, exc)

    raw_zones = []
    try:
        for z in client.get_activity_hr_in_timezones(activity_id) or []:
            raw_zones.append({
                "zone": _int(z.get("zoneNumber")),
                "secs": round(_num(z.get("secsInZone")), 1),
                "low": _int(z.get("zoneLowBoundary")),
            })
    except Exception as exc:
        logger.warning("garmin zones %s failed: %s", activity_id, exc)

    total_z = sum(z["secs"] for z in raw_zones) or 1.0
    zones = [{**z, "pct": round(z["secs"] / total_z * 100)} for z in raw_zones]
    return {"summary": summary, "hr_step": hr_step, "hr": hr, "km_splits": km_splits, "zones": zones}


async def _try_acquire_lock(session: AsyncSession) -> bool:
    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "postgresql":
        res = await session.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": GARMIN_LOCK_ID})
        return bool(res.scalar())
    if _local_sync_lock.locked():
        return False
    await _local_sync_lock.acquire()
    return True


async def _release_lock(session: AsyncSession) -> None:
    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "postgresql":
        await session.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": GARMIN_LOCK_ID})
    elif _local_sync_lock.locked():
        _local_sync_lock.release()


async def clear_stale_partial_flags(session: AsyncSession) -> int:
    today = today_shanghai()
    stmt = (
        update(DailyLog)
        .where(DailyLog.log_date < today, DailyLog.is_partial.is_(True))
        .values(is_partial=False)
    )
    res = await session.execute(stmt)
    await session.commit()
    return int(res.rowcount or 0)


async def get_garmin_status(session: AsyncSession) -> dict:
    gs = await session.get(GarminSyncState, 1)
    if gs is None:
        return {"user_name": "", "last_sync_at": None, "token_status": "unknown", "acwr": None}
    return {
        "user_name": gs.user_name,
        "last_sync_at": gs.last_sync_at.isoformat() if gs.last_sync_at else None,
        "last_attempt_at": gs.last_attempt_at.isoformat() if gs.last_attempt_at else None,
        "last_error": gs.last_error,
        "last_summary": gs.last_summary,
        "token_status": gs.token_status,
        "acwr": gs.acwr_json,
    }


async def sync_garmin(session: AsyncSession, days: int | None = None, *, is_manual: bool = False) -> dict:
    settings = get_settings()
    gs = await session.get(GarminSyncState, 1)
    if gs is None:
        gs = GarminSyncState(id=1)
        session.add(gs)
        await session.flush()

    now = now_shanghai()
    if not is_manual and gs.last_attempt_at and gs.last_error:
        last_att = ensure_aware_shanghai(gs.last_attempt_at)
        if last_att and (now - last_att) < dt.timedelta(minutes=settings.garmin_auto_cooldown_minutes):
            return {"skipped": True, "reason": "cooldown"}

    if not await _try_acquire_lock(session):
        raise APIError(409, "SYNC_IN_PROGRESS", "Garmin 同步任务正在执行中，请稍后再试")

    try:
        if days is None:
            if gs.last_sync_at:
                last_dt = ensure_aware_shanghai(gs.last_sync_at)
                gap = (now - last_dt).days if last_dt else 7
                days = max(3, min(14, gap + 2))
            else:
                days = 14
        days = max(1, min(days, 90))

        gs.last_attempt_at = now
        await session.commit()

        payload = await asyncio.to_thread(
            _fetch_summary_sync, days, settings.garmin_tokens_dir, settings.garmin_is_cn
        )

        today = today_shanghai()
        for row in payload.get("days", []):
            d = dt.date.fromisoformat(row["date"])
            active = float(row.get("activeKcal") or 0)
            burn = garmin_burn_kcal(active)
            log = await session.get(DailyLog, d)
            if log is None:
                session.add(
                    DailyLog(
                        log_date=d,
                        intake_kcal=0,
                        burn_kcal=burn,
                        state=-1,
                        source=1,
                        steps=int(row.get("steps") or 0),
                        resting_hr=int(row.get("restingHr") or 0),
                        active_kcal=active,
                        sleep_seconds=int(row.get("sleepSeconds") or 0),
                        is_partial=(d == today),
                    )
                )
            else:
                # Preserve intake_kcal strictly!
                log.burn_kcal = burn
                log.source = 1
                log.steps = int(row.get("steps") or 0)
                log.resting_hr = int(row.get("restingHr") or 0)
                log.active_kcal = active
                log.sleep_seconds = int(row.get("sleepSeconds") or 0)
                log.is_partial = (d == today)

        for act in payload.get("activities", []):
            rid = int(act["id"])
            if rid <= 0:
                continue
            try:
                started = dt.datetime.fromisoformat(act["start"])
                if started.tzinfo is None:
                    started = started.replace(tzinfo=SHANGHAI_TZ)
            except Exception:
                continue
            dist_km = round(float(act.get("distanceM") or 0) / 1000.0, 3)
            dur_s = int(act.get("durationS") or 0)
            pace = int(round(dur_s / dist_km)) if dist_km > 0.05 else 0
            existing = (await session.execute(select(Workout).where(Workout.remote_id == rid))).scalar_one_or_none()
            if existing is None:
                session.add(
                    Workout(
                        remote_id=rid,
                        started_at=started,
                        title=act.get("name") or "训练",
                        workout_type=map_workout_type(act.get("type") or ""),
                        distance_km=dist_km,
                        duration_seconds=dur_s,
                        moving_seconds=int(act.get("movingS") or dur_s),
                        avg_pace_sec_km=pace,
                        kcal=float(act.get("kcal") or 0),
                        avg_hr=int(act.get("avgHr") or 0),
                        max_hr=int(act.get("maxHr") or 0),
                        training_load=float(act.get("load") or 0),
                        te_label=act.get("teLabel") or "",
                    )
                )
            else:
                existing.title = act.get("name") or existing.title
                existing.distance_km = dist_km
                existing.duration_seconds = dur_s
                existing.moving_seconds = int(act.get("movingS") or dur_s)
                existing.avg_pace_sec_km = pace
                existing.kcal = float(act.get("kcal") or 0)
                existing.avg_hr = int(act.get("avgHr") or 0)
                existing.max_hr = int(act.get("maxHr") or 0)
                existing.training_load = float(act.get("load") or 0)
                existing.te_label = act.get("teLabel") or ""

        for w in payload.get("weighIns", []):
            await upsert_weight(
                session,
                dt.date.fromisoformat(w["date"]),
                float(w["kg"]),
                "08:00",
                source="garmin",
            )

        gs.user_name = payload.get("user") or gs.user_name
        gs.last_sync_at = now_shanghai()
        gs.last_error = None
        gs.token_status = "ok"
        gs.acwr_json = payload.get("acwr")
        gs.last_summary = (
            f"days={len(payload.get('days', []))}, "
            f"activities={len(payload.get('activities', []))}, "
            f"weights={len(payload.get('weighIns', []))}"
        )
        await session.commit()
        await clear_stale_partial_flags(session)
        return {"ok": True, "days_window": days, "summary": gs.last_summary, "acwr": gs.acwr_json}
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        gs.last_error = err_msg
        if any(k in err_msg.lower() for k in ("token", "auth", "login", "unauthorized", "401")):
            gs.token_status = "expired"
        await session.commit()
        raise APIError(502, "GARMIN_TOKEN_EXPIRED" if gs.token_status == "expired" else "GARMIN_SYNC_FAILED", err_msg) from exc
    finally:
        await _release_lock(session)


def serialize_workout(w: Workout) -> dict:
    return {
        "id": w.id,
        "remote_id": w.remote_id,
        "started_at": w.started_at.isoformat(),
        "title": w.title,
        "workout_type": w.workout_type,
        "workout_type_name": WORKOUT_TYPE_NAMES.get(w.workout_type, "other"),
        "distance_km": round(float(w.distance_km), 2),
        "duration_seconds": int(w.duration_seconds),
        "moving_seconds": int(w.moving_seconds),
        "avg_pace_sec_km": int(w.avg_pace_sec_km),
        "kcal": round(float(w.kcal), 1),
        "avg_hr": int(w.avg_hr),
        "max_hr": int(w.max_hr),
        "training_load": round(float(w.training_load), 1),
        "te_label": w.te_label,
        "has_detail_cache": w.detail_json is not None,
    }


async def list_workouts(session: AsyncSession, limit: int = 30, offset: int = 0) -> dict:
    stmt = select(Workout).order_by(Workout.started_at.desc()).limit(limit).offset(offset)
    rows = list((await session.execute(stmt)).scalars().all())
    today = today_shanghai()
    week_start = today - dt.timedelta(days=today.weekday())
    week_rows = list(
        (
            await session.execute(
                select(Workout).where(
                    Workout.started_at >= dt.datetime.combine(week_start, dt.time.min, tzinfo=SHANGHAI_TZ)
                )
            )
        ).scalars().all()
    )
    hr_vals = [int(w.avg_hr) for w in week_rows if int(w.avg_hr) > 0]
    gs = await session.get(GarminSyncState, 1)
    return {
        "week_summary": {
            "count": len(week_rows),
            "total_kcal": round(sum(float(w.kcal) for w in week_rows), 1),
            "total_duration_seconds": sum(int(w.duration_seconds) for w in week_rows),
            "total_distance_km": round(sum(float(w.distance_km) for w in week_rows), 2),
            "avg_hr": int(round(sum(hr_vals) / len(hr_vals))) if hr_vals else 0,
            "acwr": gs.acwr_json if gs else None,
        },
        "items": [serialize_workout(w) for w in rows],
    }


async def get_workout_detail(session: AsyncSession, workout_id: int, *, force: bool = False) -> dict:
    w = await session.get(Workout, workout_id)
    if w is None:
        raise APIError(404, "NOT_FOUND", f"训练记录不存在: {workout_id}")

    settings = get_settings()
    fetched = ensure_aware_shanghai(w.detail_fetched_at)
    is_fresh = (
        w.detail_json is not None
        and fetched is not None
        and (now_shanghai() - fetched) < dt.timedelta(days=settings.workout_detail_cache_days)
    )
    if not force and is_fresh:
        return {"workout": serialize_workout(w), "detail": w.detail_json, "cached": True}

    if not w.remote_id:
        return {"workout": serialize_workout(w), "detail": w.detail_json, "cached": w.detail_json is not None}

    detail = await asyncio.to_thread(
        _fetch_detail_sync, int(w.remote_id), settings.garmin_tokens_dir, settings.garmin_is_cn
    )
    w.detail_json = detail
    w.detail_fetched_at = now_shanghai()
    await session.commit()
    return {"workout": serialize_workout(w), "detail": detail, "cached": False}
