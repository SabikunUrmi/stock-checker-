import uuid

from fastapi import APIRouter, Query, status

from app.core.pagination import Page, PageDep
from app.modules.inventory.dependencies import InventoryServiceDep
from app.modules.inventory.schemas import (
    AdjustRequest, BatchRead, FefoRecommendation, ReceiveStockRequest, StockLevelRead, TransactionRead,
    TransferRequest, ValuationRead,
)
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.post("/receive", response_model=BatchRead, status_code=status.HTTP_201_CREATED)
async def receive_stock(body: ReceiveStockRequest, ctx: ContextDep, service: InventoryServiceDep):
    batch = await service.receive_stock(ctx, body)
    return await service.get_batch(ctx, batch.id)


@router.get("/batches", response_model=Page[BatchRead])
async def list_batches(ctx: ContextDep, service: InventoryServiceDep, params: PageDep,
                       branch_id: uuid.UUID | None = None, medicine_id: uuid.UUID | None = None,
                       q: str | None = None,
                       status: str | None = Query(None, pattern="^(ok|near_expiry|expired|depleted)$"),
                       in_stock_only: bool = False):
    items, total = await service.list_batches(ctx, params, branch_id, medicine_id, q, status, in_stock_only)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/batches/{batch_id}", response_model=BatchRead)
async def get_batch(batch_id: uuid.UUID, ctx: ContextDep, service: InventoryServiceDep):
    return await service.get_batch(ctx, batch_id)


@router.post("/batches/{batch_id}/adjust", response_model=BatchRead)
async def adjust_batch(batch_id: uuid.UUID, body: AdjustRequest, ctx: ContextDep, service: InventoryServiceDep):
    await service.adjust_stock(ctx, batch_id, body)
    return await service.get_batch(ctx, batch_id)


@router.post("/batches/{batch_id}/transfer", response_model=BatchRead)
async def transfer_batch(batch_id: uuid.UUID, body: TransferRequest, ctx: ContextDep, service: InventoryServiceDep):
    _, dest = await service.transfer_stock(ctx, batch_id, body)
    return await service.get_batch(ctx, dest.id)


@router.get("/transactions", response_model=Page[TransactionRead])
async def list_transactions(ctx: ContextDep, service: InventoryServiceDep, params: PageDep,
                            branch_id: uuid.UUID | None = None, medicine_id: uuid.UUID | None = None,
                            batch_id: uuid.UUID | None = None, type: str | None = None):
    items, total = await service.list_transactions(ctx, params, branch_id, medicine_id, batch_id, type)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/stock-levels", response_model=list[StockLevelRead])
async def stock_levels(ctx: ContextDep, service: InventoryServiceDep, branch_id: uuid.UUID | None = None,
                       q: str | None = None, low_only: bool = False):
    return await service.stock_levels(ctx, branch_id, q, low_only)


@router.get("/valuation", response_model=ValuationRead)
async def valuation(ctx: ContextDep, service: InventoryServiceDep, branch_id: uuid.UUID | None = None):
    return await service.valuation(ctx, branch_id)


@router.get("/fefo", response_model=FefoRecommendation)
async def fefo(medicine_id: uuid.UUID, branch_id: uuid.UUID, ctx: ContextDep, service: InventoryServiceDep,
               quantity: int = Query(1, gt=0, le=1_000_000)):
    return await service.fefo_recommendation(ctx, branch_id, medicine_id, quantity)
