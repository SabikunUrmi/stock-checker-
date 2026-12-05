import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _MedicineFields(BaseModel):
    generic_name: str | None = Field(None, max_length=200)
    brand: str | None = Field(None, max_length=200)
    manufacturer: str | None = Field(None, max_length=200)
    strength: str | None = Field(None, max_length=80)
    dosage_form: str | None = Field(None, max_length=80)
    category: str | None = Field(None, max_length=120)
    barcode: str | None = Field(None, max_length=64)
    description: str | None = None

    @field_validator("barcode", "generic_name", "brand", "manufacturer", "strength", "dosage_form", "category",
                     check_fields=False)
    @classmethod
    def _blank_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class MedicineCreate(_MedicineFields):
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field("strip", min_length=1, max_length=30)
    min_stock_threshold: int = Field(0, ge=0)
    is_active: bool = True


class MedicineUpdate(_MedicineFields):
    name: str | None = Field(None, min_length=1, max_length=200)
    unit: str | None = Field(None, min_length=1, max_length=30)
    min_stock_threshold: int | None = Field(None, ge=0)
    is_active: bool | None = None


class MedicineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    generic_name: str | None
    brand: str | None
    manufacturer: str | None
    strength: str | None
    dosage_form: str | None
    category: str | None
    barcode: str | None
    unit: str
    min_stock_threshold: int
    description: str | None
    is_active: bool
    created_at: datetime
