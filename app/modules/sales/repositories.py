import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.branches.models import Branch
from app.modules.inventory.models import MedicineBatch
from app.modules.medicines.models import Medicine
from app.modules.sales.models import Sale, SaleItem


class SaleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_sale(self, sale: Sale) -> Sale:
        self.session.add(sale)
        await self.session.flush()
        return sale

    def add_item(self, item: SaleItem) -> None:
        self.session.add(item)

    async def get_sale(self, org_id, sale_id, lock: bool = False) -> Sale | None:
        stmt = select(Sale).where(Sale.id == sale_id, Sale.organization_id == org_id)
        if lock:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def items_models(self, sale_id, lock: bool = False) -> list[SaleItem]:
        stmt = select(SaleItem).where(SaleItem.sale_id == sale_id).order_by(SaleItem.id)
        if lock:
            stmt = stmt.with_for_update()
        return list((await self.session.execute(stmt)).scalars())

    async def item_rows(self, sale_ids):
        res = await self.session.execute(
            select(SaleItem, Medicine.name, MedicineBatch.batch_number, MedicineBatch.expiry_date)
            .join(Medicine, Medicine.id == SaleItem.medicine_id)
            .join(MedicineBatch, MedicineBatch.id == SaleItem.batch_id)
            .where(SaleItem.sale_id.in_(sale_ids or [uuid.uuid4()])).order_by(Medicine.name, MedicineBatch.expiry_date))
        return res.all()

    async def header_row(self, org_id, sale_id):
        res = await self.session.execute(
            select(Sale, Branch.name).join(Branch, Branch.id == Sale.branch_id)
            .where(Sale.id == sale_id, Sale.organization_id == org_id))
        return res.first()

    async def list_sales(self, org_id, branch_ids, params: PageParams, status=None, payment_method=None,
                         start: datetime | None = None, end: datetime | None = None):
        stmt = (select(Sale, Branch.name).join(Branch, Branch.id == Sale.branch_id)
                .where(Sale.organization_id == org_id, Sale.branch_id.in_(branch_ids or [uuid.uuid4()])))
        if status:
            stmt = stmt.where(Sale.status == status)
        if payment_method:
            stmt = stmt.where(Sale.payment_method == payment_method)
        if start:
            stmt = stmt.where(Sale.sold_at >= start)
        if end:
            stmt = stmt.where(Sale.sold_at < end)
        return await paginate(self.session, stmt.order_by(Sale.sold_at.desc(), Sale.id), params)
