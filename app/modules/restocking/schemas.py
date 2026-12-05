import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class RestockItem(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    medicine_id: uuid.UUID
    medicine_name: str
    available_quantity: int
    pending_po_quantity: int
    min_stock_threshold: int
    units_sold: int
    observation_days: int
    avg_daily_sales: Decimal
    days_of_stock_remaining: Decimal | None  # None = no sales history, cannot estimate
    lead_time_days: int
    lead_time_source: str
    safety_stock: int
    reorder_point: int
    target_level: int
    suggested_quantity: int
    urgency: str  # critical | high | medium | none
    unit_cost: Decimal | None
    cost_source: str | None
    estimated_cost: Decimal | None
    supplier_id: uuid.UUID | None
    supplier_name: str | None
    confidence: str  # low | ok
    calculation: list[str]


class RestockReport(BaseModel):
    as_of: date
    currency: str
    lookback_days: int
    cover_days: int
    safety_days: int
    items: list[RestockItem]
    counts: dict[str, int]
    total_estimated_cost: Decimal
    notes: list[str]
