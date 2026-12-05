import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.medicines.models import Medicine


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


class MedicineRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, med: Medicine) -> Medicine:
        self.session.add(med)
        await self.session.flush()
        return med

    async def get(self, org_id: uuid.UUID, medicine_id: uuid.UUID) -> Medicine | None:
        res = await self.session.execute(
            select(Medicine).where(Medicine.id == medicine_id, Medicine.organization_id == org_id)
        )
        return res.scalar_one_or_none()

    async def barcode_taken(self, org_id: uuid.UUID, barcode: str, exclude: uuid.UUID | None = None) -> bool:
        stmt = select(Medicine.id).where(Medicine.organization_id == org_id, Medicine.barcode == barcode)
        if exclude:
            stmt = stmt.where(Medicine.id != exclude)
        return (await self.session.execute(stmt)).first() is not None

    async def search(self, org_id: uuid.UUID, params: PageParams, q: str | None, category: str | None,
                     dosage_form: str | None, manufacturer: str | None, is_active: bool | None):
        stmt = select(Medicine).where(Medicine.organization_id == org_id)
        if q:
            like = f"%{_escape_like(q.strip())}%"
            stmt = stmt.where(or_(Medicine.name.ilike(like), Medicine.generic_name.ilike(like),
                                  Medicine.brand.ilike(like), Medicine.barcode.ilike(like)))
        if category:
            stmt = stmt.where(Medicine.category.ilike(category))
        if dosage_form:
            stmt = stmt.where(Medicine.dosage_form.ilike(dosage_form))
        if manufacturer:
            stmt = stmt.where(Medicine.manufacturer.ilike(manufacturer))
        if is_active is not None:
            stmt = stmt.where(Medicine.is_active == is_active)
        rows, total = await paginate(self.session, stmt.order_by(Medicine.name, Medicine.id), params)
        return [r[0] for r in rows], total

    async def delete(self, med: Medicine) -> None:
        await self.session.delete(med)
        await self.session.flush()

    async def categories(self, org_id: uuid.UUID) -> list[str]:
        res = await self.session.execute(
            select(Medicine.category).where(Medicine.organization_id == org_id, Medicine.category.is_not(None))
            .distinct().order_by(Medicine.category)
        )
        return list(res.scalars())
