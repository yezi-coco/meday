from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class FoodInput(BaseModel):
    name: str = Field(..., min_length=1)
    grams: float = Field(..., ge=0)
    # Optional explicit per-100g nutrition
    kcal: float | None = Field(default=None, ge=0)
    carb: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    energy_kj: float | None = Field(default=None, ge=0)
    # Optional explicit absolute totals for this serving (takes highest priority)
    total_kcal: float | None = Field(default=None, ge=0)
    total_carb: float | None = Field(default=None, ge=0)
    total_protein: float | None = Field(default=None, ge=0)
    total_fat: float | None = Field(default=None, ge=0)


class MealCreateRequest(BaseModel):
    date: str = "today"
    type: str = Field(..., min_length=1)
    time: str | None = None
    mode: Literal["append", "replace"] = "append"
    foods: list[FoodInput] = Field(..., min_length=1)


class MealDeleteRequest(BaseModel):
    meal_id: int | None = None
    date: str | None = None
    type: str | None = None


class FoodUpdateRequest(BaseModel):
    date: str | None = None
    type: str | None = None
    name: str | None = None
    grams: float | None = Field(default=None, ge=0)
    kcal: float | None = Field(default=None, ge=0)
    carb: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    total_kcal: float | None = Field(default=None, ge=0)
    total_carb: float | None = Field(default=None, ge=0)
    total_protein: float | None = Field(default=None, ge=0)
    total_fat: float | None = Field(default=None, ge=0)


class FoodDeleteRequest(BaseModel):
    date: str | None = None
    type: str | None = None
    name: str | None = None


class DraftEntryInput(BaseModel):
    dates: list[str] = Field(..., min_length=1)
    type: str = Field(..., min_length=1)
    time: str | None = None
    mode: Literal["append", "replace"] = "append"
    foods: list[FoodInput] = Field(..., min_length=1)


class MealPreviewRequest(BaseModel):
    entries: list[DraftEntryInput] = Field(..., min_length=1)


class DraftPatchItem(BaseModel):
    name: str = Field(..., min_length=1)
    canonical_name: str | None = None
    # Per-100g nutrition (preferred for reusable library items)
    kcal: float | None = Field(default=None, ge=0)
    carb: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    energy_kj: float | None = Field(default=None, ge=0)
    # Or serving absolute totals (e.g., KFC egg tart 1 portion)
    total_kcal: float | None = Field(default=None, ge=0)
    total_carb: float | None = Field(default=None, ge=0)
    total_protein: float | None = Field(default=None, ge=0)
    total_fat: float | None = Field(default=None, ge=0)
    category: str = "其他"
    alias: str = ""
    serving: float = Field(default=100, gt=0)
    note: str = ""
    save_to_library: bool = False


class DraftPatchRequest(BaseModel):
    items: list[DraftPatchItem] = Field(..., min_length=1)
    save_to_library: bool = False


class LibraryUpsertRequest(BaseModel):
    name: str = Field(..., min_length=1)
    alias: str = ""
    kcal: float | None = Field(default=None, ge=0)
    energy_kj: float | None = Field(default=None, ge=0)
    carb: float = Field(default=0, ge=0)
    protein: float = Field(default=0, ge=0)
    fat: float = Field(default=0, ge=0)
    serving: float = Field(default=100, gt=0)
    category: str = "其他"
    note: str = ""


class WeightUpsertRequest(BaseModel):
    date: str = "today"
    kg: float = Field(..., gt=0, lt=300)
    time: str | None = "08:00"
    raw_clothed: bool = False
    force: bool = False


class ProfileUpdateRequest(BaseModel):
    kcal: float | None = Field(default=None, gt=0)
    carb_g: float | None = Field(default=None, ge=0, alias="carbG")
    protein_g: float | None = Field(default=None, ge=0, alias="proteinG")
    fat_g: float | None = Field(default=None, ge=0, alias="fatG")
    height_cm: float | None = Field(default=None, gt=0, alias="heightCm")
    target_weight_kg: float | None = Field(default=None, gt=0, alias="targetWeightKg")
    effective_date: str | None = Field(default=None, alias="effectiveDate")
    note: str = ""

    model_config = {"populate_by_name": True}
