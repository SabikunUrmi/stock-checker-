import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import ConflictError, NotFoundError
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.medicines.models import Medicine
from app.modules.medicines.repositories import MedicineRepository
from app.modules.medicines.schemas import MedicineCreate, MedicineUpdate


class MedicineService:
    def __init__(self, session: AsyncSession, repo: MedicineRepository, audit: AuditService):
        self.session, self.repo, self.audit = session, repo, audit

    async def create(self, ctx: RequestContext, data: MedicineCreate) -> Medicine:
        ctx.require_roles(*MANAGERS)
        if data.barcode and await self.repo.barcode_taken(ctx.organization_id, data.barcode):
            raise ConflictError("A medicine with this barcode already exists")
        try:
            med = await self.repo.add(Medicine(organization_id=ctx.organization_id, **data.model_dump()))
            self.audit.record(ctx, "medicine.create", "medicine", med.id, {"name": med.name})
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("A medicine with this barcode already exists") from None
        return med

    async def get(self, ctx: RequestContext, medicine_id: uuid.UUID) -> Medicine:
        med = await self.repo.get(ctx.organization_id, medicine_id)
        if med is None:
            raise NotFoundError("Medicine not found")
        return med

    async def search(self, ctx: RequestContext, params: PageParams, q=None, category=None, dosage_form=None,
                     manufacturer=None, is_active=None):
        return await self.repo.search(ctx.organization_id, params, q, category, dosage_form, manufacturer, is_active)

    async def update(self, ctx: RequestContext, medicine_id: uuid.UUID, data: MedicineUpdate) -> Medicine:
        ctx.require_roles(*MANAGERS)
        med = await self.get(ctx, medicine_id)
        changes = data.model_dump(exclude_unset=True)
        for required in ("name", "unit", "min_stock_threshold", "is_active"):
            if required in changes and changes[required] is None:
                changes.pop(required)  # these columns are NOT NULL
        if changes.get("barcode") and await self.repo.barcode_taken(ctx.organization_id, changes["barcode"], med.id):
            raise ConflictError("A medicine with this barcode already exists")
        for k, v in changes.items():
            setattr(med, k, v)
        try:
            self.audit.record(ctx, "medicine.update", "medicine", med.id, changes)
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("A medicine with this barcode already exists") from None
        await self.session.refresh(med)
        return med

    async def delete(self, ctx: RequestContext, medicine_id: uuid.UUID) -> None:
        ctx.require_roles(*MANAGERS)
        med = await self.get(ctx, medicine_id)
        name = med.name
        try:
            await self.repo.delete(med)
            self.audit.record(ctx, "medicine.delete", "medicine", medicine_id, {"name": name})
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError(
                "This medicine has stock, sales or purchase history and cannot be deleted. Deactivate it instead."
            ) from None

    async def categories(self, ctx: RequestContext) -> list[str]:
        return await self.repo.categories(ctx.organization_id)
