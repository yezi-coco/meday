from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, DateTime, Index, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, JSONType


class MealDraft(Base):
    __tablename__ = "meal_drafts"
    __table_args__ = (Index("idx_meal_drafts_expires_at", "expires_at"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    payload_json: Mapped[dict] = mapped_column(JSONType, nullable=False)
    unmatched_json: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    all_matched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    committed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
