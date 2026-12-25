from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, BigIntPK


class Meal(Base):
    __tablename__ = "meals"
    __table_args__ = (
        CheckConstraint("meal_type BETWEEN 0 AND 3", name="ck_meals_type_range"),
        Index("idx_meals_date_type", "meal_date", "meal_type"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    meal_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    meal_time: Mapped[dt.time] = mapped_column(Time, nullable=False)
    meal_type: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0早 1午 2晚 3下午茶
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1, server_default=text("1"))
    advice_badge: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    foods: Mapped[list["MealFood"]] = relationship(
        "MealFood",
        back_populates="meal",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class MealFood(Base):
    __tablename__ = "meal_foods"
    __table_args__ = (
        CheckConstraint("grams >= 0", name="ck_meal_foods_grams_nonneg"),
        Index("idx_meal_foods_meal_id", "meal_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    meal_id: Mapped[int] = mapped_column(BigIntPK, ForeignKey("meals.id", ondelete="CASCADE"), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    grams: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False)
    kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False)
    carb_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    protein_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))
    fat_kcal: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default=text("0"))

    meal: Mapped["Meal"] = relationship("Meal", back_populates="foods")
