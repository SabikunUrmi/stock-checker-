import uuid
from datetime import date

from fastapi import APIRouter, Query

from app.modules.analytics.dependencies import AnalyticsServiceDep
from app.modules.analytics.schemas import (
    BranchComparison, DashboardMetrics, PeriodComparison, SalesPerformance, SlowMovingReport,
)
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard", response_model=DashboardMetrics)
async def dashboard(ctx: ContextDep, service: AnalyticsServiceDep, branch_id: uuid.UUID | None = None):
    return await service.dashboard(ctx, branch_id)


@router.get("/sales", response_model=SalesPerformance)
async def sales_performance(ctx: ContextDep, service: AnalyticsServiceDep, branch_id: uuid.UUID | None = None,
                            date_from: date | None = None, date_to: date | None = None,
                            sort_by: str = Query("revenue", pattern="^(revenue|gross_profit|margin_pct|units)$"),
                            limit: int = Query(10, ge=0, le=100)):
    return await service.sales_performance(ctx, date_from, date_to, branch_id, sort_by, limit)


@router.get("/compare-periods", response_model=PeriodComparison)
async def compare_periods(ctx: ContextDep, service: AnalyticsServiceDep, branch_id: uuid.UUID | None = None):
    return await service.compare_periods(ctx, branch_id)


@router.get("/slow-moving", response_model=SlowMovingReport)
async def slow_moving(ctx: ContextDep, service: AnalyticsServiceDep, branch_id: uuid.UUID | None = None,
                      days: int | None = Query(None, ge=1, le=730)):
    return await service.slow_moving(ctx, days, branch_id)


@router.get("/branches", response_model=BranchComparison)
async def branch_comparison(ctx: ContextDep, service: AnalyticsServiceDep, date_from: date | None = None,
                            date_to: date | None = None):
    return await service.compare_branches(ctx, date_from, date_to)
