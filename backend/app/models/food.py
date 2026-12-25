from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, Index, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, BigIntPK


class FoodLibraryItem(Base):
    __tablename__ = "food_library"
    __table_args__ = (Index("idx_food_library_category", "category"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    alias: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    kcal: Mapped[float] = mapped_column(Numeric(7, 2), nullable=False, default=0, server_default=text("0"))
    carb: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0, server_default=text("0"))
    protein: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0, server_default=text("0"))
    fat: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0, server_default=text("0"))
    serving: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=100, server_default=text("100"))
    category: Mapped[str] = mapped_column(Text, nullable=False, default="其他", server_default=text("'其他'"))
    note: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
