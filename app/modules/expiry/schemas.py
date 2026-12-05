from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.core.money import Qty
from app.modules.inventory.schemas import BatchRead


class ExpiryBucket(BaseModel):
    key: str
    label: str
    batches: int
    units: int
    cost_exposure: Decimal
    retail_value: Decimal


class ExpiryDashboard(BaseModel):
    currency: str
    as_of: date
    warning_days: int
    expired_batches: int
    expired_units: int
    expired_cost_exposure: Decimal
    near_expiry_batches: int
    near_expiry_units: int
    near_expiry_cost_exposure: Decimal
    buckets: list[ExpiryBucket]
    note: str = "Exposure = current_quantity x purchase_price. Expired stock is not saleable and is never removed automatically."


class RemoveExpiredRequest(BaseModel):
    quantity: Qty | None = None  # default: remove the whole remaining quantity
    reason: str | None = Field(None, max_length=500)


class SupplierReturnRequest(BaseModel):
    quantity: Qty
    reason: str = Field(min_length=3, max_length=500)


class ExpiryActionResult(BaseModel):
    action: str
    quantity: int
    cost_value: Decimal
    batch: BatchRead
