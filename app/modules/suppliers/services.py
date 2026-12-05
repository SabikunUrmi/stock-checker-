import uuid
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import ConflictError, NotFoundError
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.medicines.repositories import MedicineRepository
from app.modules.suppliers.models import Supplier, SupplierMedicine, SupplierPriceHistory
from app.modules.suppliers.repositories import SupplierRepository
from app.modules.suppliers.schemas import SupplierCreate, SupplierMedicineSet, SupplierUpdate


class SupplierService:
    def __init__(self, session: AsyncSession, repo: SupplierRepository, medicines: MedicineRepository,
                 audit: AuditService):
        self.session, self.repo, self.medicines, self.audit = session, repo, medicines, audit

    async def create(self, ctx: RequestContext, data: SupplierCreate) -> Supplier:
        ctx.require_roles(*MANAGERS)
        if await self.repo.name_exists(ctx.organization_id, data.name):
            raise ConflictError("A supplier with this name already exists")
        try:
            s = await self.repo.add(Supplier(organization_id=ctx.organization_id, **data.model_dump()))
            self.audit.record(ctx, "supplier.create", "supplier", s.id, {"name": s.name})
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("A supplier with this name already exists") from None
        return s

    async def get(self, ctx: RequestContext, supplier_id: uuid.UUID) -> Supplier:
        s = await self.repo.get(ctx.organization_id, supplier_id)
        if s is None:
            raise NotFoundError("Supplier not found")
        return s

    async def search(self, ctx: RequestContext, params: PageParams, q=None, is_active=None):
        return await self.repo.search(ctx.organization_id, params, q, is_active)

    async def update(self, ctx: RequestContext, supplier_id: uuid.UUID, data: SupplierUpdate) -> Supplier:
        ctx.require_roles(*MANAGERS)
        s = await self.get(ctx, supplier_id)
        changes = data.model_dump(exclude_unset=True)
        for required in ("name", "lead_time_days", "is_active"):
            if required in changes and changes[required] is None:
                changes.pop(required)
        if "name" in changes and await self.repo.name_exists(ctx.organization_id, changes["name"], s.id):
            raise ConflictError("A supplier with this name already exists")
        for k, v in changes.items():
            setattr(s, k, v)
        self.audit.record(ctx, "supplier.update", "supplier", s.id, changes)
        await self.session.commit()
        await self.session.refresh(s)
        return s

    async def set_catalog_price(self, ctx: RequestContext, supplier_id: uuid.UUID, data: SupplierMedicineSet):
        ctx.require_roles(*MANAGERS)
        await self.get(ctx, supplier_id)
        if await self.medicines.get(ctx.organization_id, data.medicine_id) is None:
            raise NotFoundError("Medicine not found")
        await self.record_price(ctx, supplier_id, data.medicine_id, data.unit_price, "manual")
        self.audit.record(ctx, "supplier.catalog_price", "supplier", supplier_id,
                          {"medicine_id": data.medicine_id, "unit_price": data.unit_price})
        await self.session.commit()

    async def record_price(self, ctx: RequestContext, supplier_id: uuid.UUID, medicine_id: uuid.UUID,
                           price: Decimal, source: str, purchase_order_id: uuid.UUID | None = None) -> None:
        """Upsert the catalog entry and append price history. Does NOT commit."""
        entry = await self.repo.get_catalog_entry(supplier_id, medicine_id)
        if entry is None:
            await self.repo.add_catalog_entry(SupplierMedicine(
                organization_id=ctx.organization_id, supplier_id=supplier_id, medicine_id=medicine_id,
                last_unit_price=price))
        else:
            entry.last_unit_price = price
        await self.repo.add_price_history(SupplierPriceHistory(
            organization_id=ctx.organization_id, supplier_id=supplier_id, medicine_id=medicine_id,
            unit_price=price, recorded_on=ctx.today(), source=source, purchase_order_id=purchase_order_id))

    async def list_catalog(self, ctx: RequestContext, supplier_id: uuid.UUID):
        await self.get(ctx, supplier_id)
        rows = await self.repo.list_catalog(ctx.organization_id, supplier_id)
        return [{"medicine_id": m, "medicine_name": n, "last_unit_price": p} for m, n, p in rows]

    async def price_history(self, ctx: RequestContext, supplier_id: uuid.UUID, medicine_id: uuid.UUID | None):
        await self.get(ctx, supplier_id)
        return await self.repo.list_price_history(ctx.organization_id, supplier_id, medicine_id)
