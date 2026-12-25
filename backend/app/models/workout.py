from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, BigIntPK, JSONType


class Workout(Base):
    __tablename__ = "workouts"
    __table_args__ = (Index("idx_workouts_started_at", text("started_at DESC")),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    remote_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, unique=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    workout_type: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default=text("0"))
    distance_km: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, default=0, server_default=text("0"))
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    moving_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    avg_pace_sec_km: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    kcal: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False, default=0, server_default=text("0"))
    avg_hr: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    max_hr: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    training_load: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0, server_default=text("0"))
    te_label: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    detail_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    detail_fetched_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class GarminSyncState(Base):
    __tablename__ = "garmin_sync_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_garmin_sync_state_singleton"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1, server_default=text("1"))
    user_name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    last_sync_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_status: Mapped[str] = mapped_column(Text, nullable=False, default="unknown", server_default=text("'unknown'"))
    yesterday_retry_day: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    acwr_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
