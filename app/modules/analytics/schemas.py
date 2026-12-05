import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class Period(BaseModel):
    date_from: date
    date_to: date


class SalesTotals(BaseModel):
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    margin_pct: Decimal | None
    units_sold: int
    sales_count: int
    average_sale_value: Decimal | None


class MedicineSales(BaseModel):
    medicine_id: uuid.UUID
    medicine_name: str
    units_sold: int
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    margin_pct: Decimal | None


class DailySales(BaseModel):
    date: date
    revenue: Decimal
    gross_profit: Decimal
    sales_count: int


class SalesPerformance(BaseModel):
    currency: str
    period: Period
    branch_id: uuid.UUID | None
    totals: SalesTotals
    sort_by: str
    top_medicines: list[MedicineSales]
    daily: list[DailySales]
    note: str = "Figures are net of returns; cancelled sales are excluded. Gross profit = revenue - purchase cost of units sold."


class PeriodTotals(BaseModel):
    period: Period
    totals: SalesTotals


class Change(BaseModel):
    revenue_change: Decimal
    revenue_change_pct: Decimal | None
    gross_profit_change: Decimal
    gross_profit_change_pct: Decimal | None
    units_change: int
    sales_count_change: int


class PeriodComparison(BaseModel):
    currency: str
    current: PeriodTotals
    previous_same_span: PeriodTotals
    previous_full_month: PeriodTotals
    change_vs_same_span: Change
    note: str


class SlowMovingItem(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    medicine_id: uuid.UUID
    medicine_name: str
    units_in_stock: int
    tied_up_cost: Decimal
    last_sold_at: datetime | None
    days_since_last_sale: int | None
    days_in_stock: int


class SlowMovingReport(BaseModel):
    currency: str
    days: int
    items: list[SlowMovingItem]
    total_tied_up_cost: Decimal
    note: str


class BranchPerformance(BaseModel):
    branch_id: uuid.UUID
    branch_name: str
    revenue: Decimal
    gross_profit: Decimal
    margin_pct: Decimal | None
    sales_count: int
    units_sold: int
    inventory_cost_value: Decimal
    expired_cost_value: Decimal
    low_stock_count: int
    stockout_risk_count: int
    critical_count: int


class BranchComparison(BaseModel):
    currency: str
    period: Period
    branches: list[BranchPerformance]
    highest_stockout_risk_branch: str | None
    note: str


class DashboardMetrics(BaseModel):
    currency: str
    as_of: date
    total_inventory_value: Decimal
    total_active_medicines: int
    low_stock_products: int
    near_expiry_batches: int
    expired_inventory_value: Decimal
    todays_sales: Decimal
    todays_sales_count: int
    pending_purchase_orders: int
    pending_purchase_order_value: Decimal
    stockout_risks: int
    sales_last_14_days: list[DailySales]
    top_medicines_30d: list[MedicineSales]
