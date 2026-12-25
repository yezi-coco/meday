from __future__ import annotations

import datetime as dt

from sqlalchemy import CheckConstraint, Date, DateTime, Numeric, SmallInteger, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, BigIntPK


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (CheckConstraint("id = 1", name="ck_user_profiles_singleton"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1, server_default=text("1"))
    daily_target_kcal: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False, default=1900, server_default=text("1900"))
    carb_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=265, server_default=text("265"))
    protein_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=80, server_default=text("80"))
    fat_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=58, server_default=text("58"))
    height_cm: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=176, server_default=text("176"))
    target_weight_kg: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=60.0, server_default=text("60.0"))
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TargetSchedule(Base):
    __tablename__ = "target_schedules"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    effective_date: Mapped[dt.date] = mapped_column(Date, nullable=False, unique=True)
    daily_target_kcal: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False)
    carb_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    protein_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    fat_target_g: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
