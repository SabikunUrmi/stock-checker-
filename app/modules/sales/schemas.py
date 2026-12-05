import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.core.money import Money, Qty

PAYMENT_METHODS = "^(cash|card|mobile_banking|other)$"


class SaleItemIn(BaseModel):
    medicine_id: uuid.UUID
    quantity: Qty
    unit_price: Money | None = None  # default: each batch's own selling price


class SaleCreate(BaseModel):
    branch_id: uuid.UUID
    items: list[SaleItemIn] = Field(min_length=1, max_length=100)
    discount_amount: Money = Decimal("0")
    payment_method: str = Field("cash", pattern=PAYMENT_METHODS)
    customer_name: str | None = Field(None, max_length=200)
    notes: str | None = Field(None, max_length=1000)


class ReturnLine(BaseModel):
    sale_item_id: uuid.UUID
    quantity: Qty


class SaleReturn(BaseModel):
    items: list[ReturnLine] = Field(min_length=1)
    reason: str | None = Field(None, max_length=500)

    @field_validator("items")
    @classmethod
    def _unique(cls, v):
        ids = [i.sale_item_id for i in v]
        if len(ids) != len(set(ids)):
            raise ValueError("each sale item may appear only once")
        return v


class SaleCancel(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class SaleItemRead(BaseModel):
    id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date
    quantity: int
    returned_quantity: int
    unit_price: Decimal
    line_discount: Decimal
    line_total: Decimal
    returned_amount: Decimal


class SaleRead(BaseModel):
    id: uuid.UUID
    sale_number: str
    status: str
    branch_id: uuid.UUID
    branch_name: str
    payment_method: str
    customer_name: str | None
    notes: str | None
    subtotal: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    refunded_amount: Decimal
    net_amount: Decimal
    sold_at: datetime
    items: list[SaleItemRead]
