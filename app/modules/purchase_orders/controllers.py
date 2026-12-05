import uuid

from fastapi import APIRouter, Query, status

from app.core.pagination import Page, PageDep
from app.modules.organizations.dependencies import ContextDep
from app.modules.purchase_orders.dependencies import PurchaseOrderServiceDep
from app.modules.purchase_orders.schemas import PaymentCreate, PaymentRead, POCreate, PORead, POReceive, POUpdate

router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])


@router.post("", response_model=PORead, status_code=status.HTTP_201_CREATED)
async def create_po(body: POCreate, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.create(ctx, body)


@router.get("", response_model=Page[PORead])
async def list_pos(ctx: ContextDep, service: PurchaseOrderServiceDep, params: PageDep,
                   status: str | None = Query(None, pattern="^(draft|submitted|partially_received|received|cancelled)$"),
                   supplier_id: uuid.UUID | None = None, branch_id: uuid.UUID | None = None,
                   open_only: bool = False):
    items, total = await service.list(ctx, params, status, supplier_id, branch_id, open_only)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/{po_id}", response_model=PORead)
async def get_po(po_id: uuid.UUID, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.get(ctx, po_id)


@router.patch("/{po_id}", response_model=PORead)
async def update_po(po_id: uuid.UUID, body: POUpdate, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.update(ctx, po_id, body)


@router.post("/{po_id}/submit", response_model=PORead)
async def submit_po(po_id: uuid.UUID, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.submit(ctx, po_id)


@router.post("/{po_id}/cancel", response_model=PORead)
async def cancel_po(po_id: uuid.UUID, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.cancel(ctx, po_id)


@router.post("/{po_id}/receive", response_model=PORead)
async def receive_po(po_id: uuid.UUID, body: POReceive, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.receive(ctx, po_id, body)


@router.get("/{po_id}/payments", response_model=list[PaymentRead])
async def list_payments(po_id: uuid.UUID, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.list_payments(ctx, po_id)


@router.post("/{po_id}/payments", response_model=PORead, status_code=status.HTTP_201_CREATED)
async def add_payment(po_id: uuid.UUID, body: PaymentCreate, ctx: ContextDep, service: PurchaseOrderServiceDep):
    return await service.add_payment(ctx, po_id, body)
