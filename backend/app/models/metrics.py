from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Integer, Numeric, SmallInteger, Text, Time, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Weight(Base):
    __tablename__ = "weights"
    __table_args__ = (
        CheckConstraint("kg > 0 AND kg < 300", name="ck_weights_kg_range"),
        CheckConstraint("source IN ('agent', 'garmin', 'migration')", name="ck_weights_source"),
    )

    weight_date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    measured_time: Mapped[dt.time] = mapped_column(Time, nullable=False, default=dt.time(8, 0), server_default=text("'08:00:00'"))
    kg: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, default="agent", server_default=text("'agent'"))
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DailyLog(Base):
    __tablename__ = "daily_logs"

    log_date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    intake_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    burn_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    state: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=-1, server_default=text("-1"))
    source: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0, server_default=text("0"))
    steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    resting_hr: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    active_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    sleep_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    is_partial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
