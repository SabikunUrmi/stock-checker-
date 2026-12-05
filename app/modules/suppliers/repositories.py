import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.medicines.models import Medicine
from app.modules.suppliers.models import Supplier, SupplierMedicine, SupplierPriceHistory


class SupplierRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, supplier: Supplier) -> Supplier:
        self.session.add(supplier)
        await self.session.flush()
        return supplier

    async def get(self, org_id: uuid.UUID, supplier_id: uuid.UUID) -> Supplier | None:
        res = await self.session.execute(
            select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
        )
        return res.scalar_one_or_none()

    async def name_exists(self, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> bool:
        stmt = select(Supplier.id).where(Supplier.organization_id == org_id, Supplier.name.ilike(name))
        if exclude:
            stmt = stmt.where(Supplier.id != exclude)
        return (await self.session.execute(stmt)).first() is not None

    async def search(self, org_id: uuid.UUID, params: PageParams, q: str | None, is_active: bool | None):
        stmt = select(Supplier).where(Supplier.organization_id == org_id)
        if q:
            like = "%" + q.strip().replace("%", r"\%").replace("_", r"\_") + "%"
            stmt = stmt.where(Supplier.name.ilike(like) | Supplier.contact_person.ilike(like))
        if is_active is not None:
            stmt = stmt.where(Supplier.is_active == is_active)
        rows, total = await paginate(self.session, stmt.order_by(Supplier.name), params)
        return [r[0] for r in rows], total

    async def get_catalog_entry(self, supplier_id: uuid.UUID, medicine_id: uuid.UUID) -> SupplierMedicine | None:
        res = await self.session.execute(
            select(SupplierMedicine).where(
                SupplierMedicine.supplier_id == supplier_id, SupplierMedicine.medicine_id == medicine_id
            )
        )
        return res.scalar_one_or_none()

    async def add_catalog_entry(self, entry: SupplierMedicine) -> None:
        self.session.add(entry)
        await self.session.flush()

    async def list_catalog(self, org_id: uuid.UUID, supplier_id: uuid.UUID):
        res = await self.session.execute(
            select(SupplierMedicine.medicine_id, Medicine.name, SupplierMedicine.last_unit_price)
            .join(Medicine, Medicine.id == SupplierMedicine.medicine_id)
            .where(SupplierMedicine.organization_id == org_id, SupplierMedicine.supplier_id == supplier_id)
            .order_by(Medicine.name)
        )
        return res.all()

    async def add_price_history(self, row: SupplierPriceHistory) -> None:
        self.session.add(row)

    async def list_price_history(self, org_id: uuid.UUID, supplier_id: uuid.UUID, medicine_id: uuid.UUID | None):
        stmt = select(SupplierPriceHistory).where(
            SupplierPriceHistory.organization_id == org_id, SupplierPriceHistory.supplier_id == supplier_id
        )
        if medicine_id:
            stmt = stmt.where(SupplierPriceHistory.medicine_id == medicine_id)
        res = await self.session.execute(stmt.order_by(SupplierPriceHistory.recorded_on.desc(),
                                                       SupplierPriceHistory.created_at.desc()))
        return list(res.scalars())

    async def lead_time_for_medicines(self, org_id: uuid.UUID, medicine_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, Decimal, uuid.UUID, str]]:
        """Best (lowest lead time, then lowest price) active supplier per medicine:
        medicine_id -> (lead_time_days, last_unit_price, supplier_id, supplier_name)."""
        if not medicine_ids:
            return {}
        res = await self.session.execute(
            select(SupplierMedicine.medicine_id, Supplier.lead_time_days, SupplierMedicine.last_unit_price,
                   Supplier.id, Supplier.name)
            .join(Supplier, Supplier.id == SupplierMedicine.supplier_id)
            .where(SupplierMedicine.organization_id == org_id, SupplierMedicine.medicine_id.in_(medicine_ids),
                   Supplier.is_active.is_(True))
            .order_by(SupplierMedicine.medicine_id, Supplier.lead_time_days, SupplierMedicine.last_unit_price)
        )
        out: dict = {}
        for mid, lead, price, sid, sname in res:
            out.setdefault(mid, (lead, Decimal(price), sid, sname))  # first row = best
        return out
