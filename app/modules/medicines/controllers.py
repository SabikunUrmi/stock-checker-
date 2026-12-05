import uuid

from fastapi import APIRouter, status

from app.core.pagination import Page, PageDep
from app.modules.medicines.dependencies import MedicineServiceDep
from app.modules.medicines.schemas import MedicineCreate, MedicineRead, MedicineUpdate
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/medicines", tags=["medicines"])


@router.post("", response_model=MedicineRead, status_code=status.HTTP_201_CREATED)
async def create_medicine(body: MedicineCreate, ctx: ContextDep, service: MedicineServiceDep):
    return await service.create(ctx, body)


@router.get("", response_model=Page[MedicineRead])
async def list_medicines(ctx: ContextDep, service: MedicineServiceDep, params: PageDep, q: str | None = None,
                         category: str | None = None, dosage_form: str | None = None,
                         manufacturer: str | None = None, is_active: bool | None = None):
    items, total = await service.search(ctx, params, q, category, dosage_form, manufacturer, is_active)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/categories", response_model=list[str])
async def list_categories(ctx: ContextDep, service: MedicineServiceDep):
    return await service.categories(ctx)


@router.get("/{medicine_id}", response_model=MedicineRead)
async def get_medicine(medicine_id: uuid.UUID, ctx: ContextDep, service: MedicineServiceDep):
    return await service.get(ctx, medicine_id)


@router.patch("/{medicine_id}", response_model=MedicineRead)
async def update_medicine(medicine_id: uuid.UUID, body: MedicineUpdate, ctx: ContextDep, service: MedicineServiceDep):
    return await service.update(ctx, medicine_id, body)


@router.delete("/{medicine_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_medicine(medicine_id: uuid.UUID, ctx: ContextDep, service: MedicineServiceDep):
    await service.delete(ctx, medicine_id)
