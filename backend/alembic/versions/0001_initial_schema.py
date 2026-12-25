"""Initial MeDay schema (10 tables + singleton seeds).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.SmallInteger(), primary_key=True, server_default=sa.text("1")),
        sa.Column("daily_target_kcal", sa.Numeric(7, 2), nullable=False, server_default=sa.text("1900")),
        sa.Column("carb_target_g", sa.Numeric(6, 2), nullable=False, server_default=sa.text("265")),
        sa.Column("protein_target_g", sa.Numeric(6, 2), nullable=False, server_default=sa.text("80")),
        sa.Column("fat_target_g", sa.Numeric(6, 2), nullable=False, server_default=sa.text("58")),
        sa.Column("height_cm", sa.Numeric(5, 2), nullable=False, server_default=sa.text("176")),
        sa.Column("target_weight_kg", sa.Numeric(5, 2), nullable=False, server_default=sa.text("60.0")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_user_profiles_singleton"),
    )

    op.create_table(
        "target_schedules",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("effective_date", sa.Date(), nullable=False, unique=True),
        sa.Column("daily_target_kcal", sa.Numeric(7, 2), nullable=False),
        sa.Column("carb_target_g", sa.Numeric(6, 2), nullable=False),
        sa.Column("protein_target_g", sa.Numeric(6, 2), nullable=False),
        sa.Column("fat_target_g", sa.Numeric(6, 2), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "food_library",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("alias", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("kcal", sa.Numeric(7, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("carb", sa.Numeric(6, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("protein", sa.Numeric(6, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("fat", sa.Numeric(6, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("serving", sa.Numeric(6, 2), nullable=False, server_default=sa.text("100")),
        sa.Column("category", sa.Text(), nullable=False, server_default=sa.text("'其他'")),
        sa.Column("note", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_food_library_category", "food_library", ["category"])

    op.create_table(
        "meals",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("meal_date", sa.Date(), nullable=False),
        sa.Column("meal_time", sa.Time(), nullable=False),
        sa.Column("meal_type", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.SmallInteger(), nullable=False, server_default=sa.text("1")),
        sa.Column("advice_badge", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("meal_type BETWEEN 0 AND 3", name="ck_meals_type_range"),
    )
    op.create_index("idx_meals_date_type", "meals", ["meal_date", "meal_type"])

    op.create_table(
        "meal_foods",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("meal_id", sa.BigInteger(), sa.ForeignKey("meals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("grams", sa.Numeric(7, 2), nullable=False),
        sa.Column("kcal", sa.Numeric(8, 2), nullable=False),
        sa.Column("carb_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("protein_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("fat_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint("grams >= 0", name="ck_meal_foods_grams_nonneg"),
    )
    op.create_index("idx_meal_foods_meal_id", "meal_foods", ["meal_id"])

    op.create_table(
        "weights",
        sa.Column("weight_date", sa.Date(), primary_key=True),
        sa.Column("measured_time", sa.Time(), nullable=False, server_default=sa.text("'08:00:00'")),
        sa.Column("kg", sa.Numeric(5, 2), nullable=False),
        sa.Column("source", sa.Text(), nullable=False, server_default=sa.text("'agent'")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kg > 0 AND kg < 300", name="ck_weights_kg_range"),
        sa.CheckConstraint("source IN ('agent', 'garmin', 'migration')", name="ck_weights_source"),
    )

    op.create_table(
        "daily_logs",
        sa.Column("log_date", sa.Date(), primary_key=True),
        sa.Column("intake_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("burn_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("state", sa.SmallInteger(), nullable=False, server_default=sa.text("-1")),
        sa.Column("source", sa.SmallInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("steps", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("resting_hr", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("active_kcal", sa.Numeric(8, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("sleep_seconds", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_partial", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "workouts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("remote_id", sa.BigInteger(), nullable=True, unique=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("workout_type", sa.SmallInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("distance_km", sa.Numeric(7, 3), nullable=False, server_default=sa.text("0")),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("moving_seconds", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_pace_sec_km", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("kcal", sa.Numeric(7, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_hr", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_hr", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("training_load", sa.Numeric(6, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("te_label", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("detail_json", json_type, nullable=True),
        sa.Column("detail_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_workouts_started_at", "workouts", [sa.text("started_at DESC")])

    op.create_table(
        "garmin_sync_state",
        sa.Column("id", sa.SmallInteger(), primary_key=True, server_default=sa.text("1")),
        sa.Column("user_name", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_summary", sa.Text(), nullable=True),
        sa.Column("token_status", sa.Text(), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("yesterday_retry_day", sa.Date(), nullable=True),
        sa.Column("acwr_json", json_type, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_garmin_sync_state_singleton"),
    )

    op.create_table(
        "meal_drafts",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column("unmatched_json", json_type, nullable=False),
        sa.Column("all_matched", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_meal_drafts_expires_at", "meal_drafts", ["expires_at"])

    # Singleton seed rows (idempotent via dialect check)
    op.execute(sa.text("INSERT INTO user_profiles (id) VALUES (1) ON CONFLICT (id) DO NOTHING"))
    op.execute(sa.text("INSERT INTO garmin_sync_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING"))


def downgrade() -> None:
    op.drop_table("meal_drafts")
    op.drop_table("garmin_sync_state")
    op.drop_table("workouts")
    op.drop_table("daily_logs")
    op.drop_table("weights")
    op.drop_table("meal_foods")
    op.drop_table("meals")
    op.drop_table("food_library")
    op.drop_table("target_schedules")
    op.drop_table("user_profiles")
