import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.money import Money, Qty


class ReceiveStockRequest(BaseModel):
    branch_id: uuid.UUID
    medicine_id: uuid.UUID
    supplier_id: uuid.UUID | None = None
    batch_number: str = Field(min_length=1, max_length=60)
    manufacturing_date: date | None = None
    expiry_date: date
    purchase_price: Money
    selling_price: Money
    quantity: Qty

    @model_validator(mode="after")
    def _dates(self):
        if self.manufacturing_date and self.manufacturing_date >= self.expiry_date:
            raise ValueError("manufacturing_date must be before expiry_date")
        return self


class AdjustRequest(BaseModel):
    quantity_delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def _nonzero(self):
        if self.quantity_delta == 0:
            raise ValueError("quantity_delta must not be zero")
        return self


class TransferRequest(BaseModel):
    to_branch_id: uuid.UUID
    quantity: Qty
    note: str | None = Field(None, max_length=500)


class BatchRead(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_name: str
    medicine_id: uuid.UUID
    medicine_name: str
    supplier_id: uuid.UUID | None
    batch_number: str
    manufacturing_date: date | None
    expiry_date: date
    purchase_price: Decimal
    selling_price: Decimal
    initial_quantity: int
    current_quantity: int
    status: str  # ok | near_expiry | expired | depleted
    days_to_expiry: int
    stock_value: Decimal  # current_quantity x purchase_price


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    batch_id: uuid.UUID
    batch_number: str | None = None
    type: str
    quantity_delta: int
    quantity_after: int
    unit_cost: Decimal | None
    reference_type: str | None
    reference_id: uuid.UUID | None
    reason: str | None
    user_id: uuid.UUID | None
    occurred_at: datetime


class StockLevelRead(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    medicine_id: uuid.UUID
    medicine_name: str
    min_stock_threshold: int
    saleable_quantity: int
    expired_quantity: int
    saleable_value: Decimal
    expired_value: Decimal
    is_low: bool


class BranchValuation(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    saleable_cost_value: Decimal
    saleable_retail_value: Decimal
    expired_cost_value: Decimal
    saleable_units: int
    expired_units: int


class ValuationRead(BaseModel):
    currency: str
    as_of: date
    method: str = "cost = current_quantity x purchase_price; expired stock is reported separately and excluded from saleable value"
    saleable_cost_value: Decimal
    saleable_retail_value: Decimal
    expired_cost_value: Decimal
    potential_gross_margin: Decimal
    branches: list[BranchValuation]


class FefoLine(BaseModel):
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date
    available_quantity: int
    allocate_quantity: int
    selling_price: Decimal


class FefoRecommendation(BaseModel):
    medicine_id: uuid.UUID
    branch_id: uuid.UUID
    requested_quantity: int
    allocated_quantity: int
    shortfall: int
    lines: list[FefoLine]
