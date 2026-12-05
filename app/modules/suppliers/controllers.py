import uuid

from fastapi import APIRouter, status

from app.core.pagination import Page, PageDep
from app.modules.organizations.dependencies import ContextDep
from app.modules.suppliers.dependencies import SupplierServiceDep
from app.modules.suppliers.schemas import (
    PriceHistoryRead, SupplierCreate, SupplierMedicineRead, SupplierMedicineSet, SupplierRead, SupplierUpdate,
)

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


@router.post("", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
async def create_supplier(body: SupplierCreate, ctx: ContextDep, service: SupplierServiceDep):
    return await service.create(ctx, body)


@router.get("", response_model=Page[SupplierRead])
async def list_suppliers(ctx: ContextDep, service: SupplierServiceDep, params: PageDep, q: str | None = None,
                         is_active: bool | None = None):
    items, total = await service.search(ctx, params, q, is_active)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/{supplier_id}", response_model=SupplierRead)
async def get_supplier(supplier_id: uuid.UUID, ctx: ContextDep, service: SupplierServiceDep):
    return await service.get(ctx, supplier_id)


@router.patch("/{supplier_id}", response_model=SupplierRead)
async def update_supplier(supplier_id: uuid.UUID, body: SupplierUpdate, ctx: ContextDep, service: SupplierServiceDep):
    return await service.update(ctx, supplier_id, body)


@router.get("/{supplier_id}/medicines", response_model=list[SupplierMedicineRead])
async def supplier_catalog(supplier_id: uuid.UUID, ctx: ContextDep, service: SupplierServiceDep):
    return await service.list_catalog(ctx, supplier_id)


@router.put("/{supplier_id}/medicines", status_code=status.HTTP_204_NO_CONTENT)
async def set_catalog_price(supplier_id: uuid.UUID, body: SupplierMedicineSet, ctx: ContextDep,
                            service: SupplierServiceDep):
    await service.set_catalog_price(ctx, supplier_id, body)


@router.get("/{supplier_id}/price-history", response_model=list[PriceHistoryRead])
async def price_history(supplier_id: uuid.UUID, ctx: ContextDep, service: SupplierServiceDep,
                        medicine_id: uuid.UUID | None = None):
    return await service.price_history(ctx, supplier_id, medicine_id)
