import uuid

from fastapi import APIRouter, Query

from app.core.pagination import Page, PageDep
from app.modules.expiry.dependencies import ExpiryServiceDep
from app.modules.expiry.schemas import (
    ExpiryActionResult, ExpiryDashboard, RemoveExpiredRequest, SupplierReturnRequest,
)
from app.modules.inventory.schemas import BatchRead
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/expiry", tags=["expiry"])


@router.get("/dashboard", response_model=ExpiryDashboard)
async def dashboard(ctx: ContextDep, service: ExpiryServiceDep, branch_id: uuid.UUID | None = None,
                    warning_days: int | None = Query(None, ge=1, le=730)):
    return await service.dashboard(ctx, branch_id, warning_days)


@router.get("/batches", response_model=Page[BatchRead])
async def expiry_batches(ctx: ContextDep, service: ExpiryServiceDep, params: PageDep,
                         status: str = Query("near_expiry", pattern="^(expired|near_expiry)$"),
                         branch_id: uuid.UUID | None = None, within_days: int | None = Query(None, ge=1, le=730)):
    items, total = await service.list_batches(ctx, params, status, branch_id, within_days)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.post("/batches/{batch_id}/remove", response_model=ExpiryActionResult)
async def remove_expired(batch_id: uuid.UUID, body: RemoveExpiredRequest, ctx: ContextDep, service: ExpiryServiceDep):
    return await service.remove_expired(ctx, batch_id, body)


@router.post("/batches/{batch_id}/supplier-return", response_model=ExpiryActionResult)
async def supplier_return(batch_id: uuid.UUID, body: SupplierReturnRequest, ctx: ContextDep,
                          service: ExpiryServiceDep):
    return await service.return_to_supplier(ctx, batch_id, body)
