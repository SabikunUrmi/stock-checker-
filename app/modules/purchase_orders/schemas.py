import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.money import Money, Qty


class POItemIn(BaseModel):
    medicine_id: uuid.UUID
    quantity: Qty
    unit_price: Money


def _unique_medicines(items: list[POItemIn]) -> list[POItemIn]:
    ids = [i.medicine_id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("each medicine may appear only once per purchase order")
    return items


class POCreate(BaseModel):
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    expected_date: date | None = None
    notes: str | None = Field(None, max_length=2000)
    items: list[POItemIn] = Field(min_length=1, max_length=200)
    _u = field_validator("items")(_unique_medicines)


class POUpdate(BaseModel):
    expected_date: date | None = None
    notes: str | None = Field(None, max_length=2000)
    items: list[POItemIn] | None = Field(None, min_length=1, max_length=200)

    @field_validator("items")
    @classmethod
    def _u(cls, v):
        return _unique_medicines(v) if v else v


class POReceiveLine(BaseModel):
    item_id: uuid.UUID
    quantity: Qty
    batch_number: str = Field(min_length=1, max_length=60)
    manufacturing_date: date | None = None
    expiry_date: date
    selling_price: Money

    @model_validator(mode="after")
    def _dates(self):
        if self.manufacturing_date and self.manufacturing_date >= self.expiry_date:
            raise ValueError("manufacturing_date must be before expiry_date")
        return self


class POReceive(BaseModel):
    lines: list[POReceiveLine] = Field(min_length=1, max_length=200)


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    method: str = Field(pattern="^(cash|bank_transfer|mobile_banking|cheque|other)$")
    paid_on: date | None = None
    reference: str | None = Field(None, max_length=100)


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    amount: Decimal
    method: str
    paid_on: date
    reference: str | None
    created_at: datetime


class POItemRead(BaseModel):
    id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    ordered_quantity: int
    received_quantity: int
    unit_price: Decimal
    line_total: Decimal


class PORead(BaseModel):
    id: uuid.UUID
    po_number: str
    status: str
    branch_id: uuid.UUID
    branch_name: str
    supplier_id: uuid.UUID
    supplier_name: str
    order_date: date
    expected_date: date | None
    notes: str | None
    total_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    payment_status: str  # unpaid | partial | paid
    items: list[POItemRead]
    created_at: datetime
