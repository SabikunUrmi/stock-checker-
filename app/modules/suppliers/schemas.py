import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.money import Money


class SupplierCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact_person: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | None = None
    address: str | None = Field(None, max_length=500)
    payment_terms: str | None = Field(None, max_length=200)
    lead_time_days: int = Field(7, ge=0, le=365)
    notes: str | None = None


class SupplierUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    contact_person: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | None = None
    address: str | None = Field(None, max_length=500)
    payment_terms: str | None = Field(None, max_length=200)
    lead_time_days: int | None = Field(None, ge=0, le=365)
    notes: str | None = None
    is_active: bool | None = None


class SupplierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    payment_terms: str | None
    lead_time_days: int
    notes: str | None
    is_active: bool
    created_at: datetime


class SupplierMedicineSet(BaseModel):
    medicine_id: uuid.UUID
    unit_price: Money


class SupplierMedicineRead(BaseModel):
    medicine_id: uuid.UUID
    medicine_name: str
    last_unit_price: Decimal


class PriceHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    medicine_id: uuid.UUID
    unit_price: Decimal
    recorded_on: date
    source: str
    purchase_order_id: uuid.UUID | None
