import uuid
from datetime import date

from fastapi import APIRouter, Query, status

from app.core.pagination import Page, PageDep
from app.modules.organizations.dependencies import ContextDep
from app.modules.sales.dependencies import SalesServiceDep
from app.modules.sales.schemas import SaleCancel, SaleCreate, SaleRead, SaleReturn

router = APIRouter(prefix="/sales", tags=["sales"])


@router.post("", response_model=SaleRead, status_code=status.HTTP_201_CREATED)
async def create_sale(body: SaleCreate, ctx: ContextDep, service: SalesServiceDep):
    return await service.create_sale(ctx, body)


@router.get("", response_model=Page[SaleRead])
async def list_sales(ctx: ContextDep, service: SalesServiceDep, params: PageDep, branch_id: uuid.UUID | None = None,
                     status: str | None = Query(None, pattern="^(completed|partially_returned|returned|cancelled)$"),
                     payment_method: str | None = Query(None, pattern="^(cash|card|mobile_banking|other)$"),
                     date_from: date | None = None, date_to: date | None = None):
    items, total = await service.list(ctx, params, branch_id, status, payment_method, date_from, date_to)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/{sale_id}", response_model=SaleRead)
async def get_sale(sale_id: uuid.UUID, ctx: ContextDep, service: SalesServiceDep):
    return await service.get(ctx, sale_id)


@router.post("/{sale_id}/cancel", response_model=SaleRead)
async def cancel_sale(sale_id: uuid.UUID, body: SaleCancel, ctx: ContextDep, service: SalesServiceDep):
    return await service.cancel_sale(ctx, sale_id, body)


@router.post("/{sale_id}/return", response_model=SaleRead)
async def return_sale_items(sale_id: uuid.UUID, body: SaleReturn, ctx: ContextDep, service: SalesServiceDep):
    return await service.return_items(ctx, sale_id, body)
