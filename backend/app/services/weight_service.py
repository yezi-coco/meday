from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import APIError
from app.models.metrics import Weight
from app.time_utils import parse_time_str


async def upsert_weight(
    session: AsyncSession,
    weight_date: dt.date,
    kg: float,
    measured_time: str | None = "08:00",
    *,
    source: str = "agent",
    force: bool = False,
) -> dict:
    existing = await session.get(Weight, weight_date)
    t_val = parse_time_str(measured_time, dt.time(8, 0))

    if existing is not None:
        # Garmin scale is authoritative over manual agent entry unless forced.
        if existing.source == "garmin" and source == "agent" and not force:
            return {
                "date": existing.weight_date.isoformat(),
                "kg": round(float(existing.kg), 2),
                "time": existing.measured_time.strftime("%H:%M"),
                "source": existing.source,
                "skipped_due_to_garmin_authority": True,
            }
        existing.kg = round(kg, 2)
        existing.measured_time = t_val
        existing.source = source
        row = existing
    else:
        row = Weight(
            weight_date=weight_date,
            measured_time=t_val,
            kg=round(kg, 2),
            source=source,
        )
        session.add(row)

    await session.commit()
    return {
        "date": row.weight_date.isoformat(),
        "kg": round(float(row.kg), 2),
        "time": row.measured_time.strftime("%H:%M"),
        "source": row.source,
        "skipped_due_to_garmin_authority": False,
    }


def attach_moving_average_7d(rows: list[Weight]) -> list[dict]:
    """Compute O(N) 7-day calendar moving average for sorted Weight rows."""
    out: list[dict] = []
    left = 0
    window_sum = 0.0
    for right, row in enumerate(rows):
        kg_val = float(row.kg)
        window_sum += kg_val
        while (row.weight_date - rows[left].weight_date).days >= 7:
            window_sum -= float(rows[left].kg)
            left += 1
        count = right - left + 1
        out.append(
            {
                "date": row.weight_date.isoformat(),
                "time": row.measured_time.strftime("%H:%M"),
                "kg": round(kg_val, 2),
                "ma7_kg": round(window_sum / count, 2),
                "source": row.source,
            }
        )
    return out


async def list_weights(
    session: AsyncSession,
    from_date: dt.date | None = None,
    to_date: dt.date | None = None,
) -> list[dict]:
    # Pull 6 extra days before from_date so ma7 is warm at the start of the range.
    query_from = (from_date - dt.timedelta(days=6)) if from_date else None
    stmt = select(Weight).order_by(Weight.weight_date.asc())
    if query_from is not None:
        stmt = stmt.where(Weight.weight_date >= query_from)
    if to_date is not None:
        stmt = stmt.where(Weight.weight_date <= to_date)
    rows = list((await session.execute(stmt)).scalars().all())
    series = attach_moving_average_7d(rows)
    if from_date is not None:
        cutoff = from_date.isoformat()
        series = [p for p in series if p["date"] >= cutoff]
    return series


async def delete_weight(session: AsyncSession, weight_date: dt.date) -> dict:
    row = await session.get(Weight, weight_date)
    if row is None:
        raise APIError(404, "NOT_FOUND", f"未找到 {weight_date.isoformat()} 的体重记录")
    await session.delete(row)
    await session.commit()
    return {"deleted_date": weight_date.isoformat()}
