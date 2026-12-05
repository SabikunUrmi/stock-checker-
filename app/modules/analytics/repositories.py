import uuid
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.branches.models import Branch
from app.modules.inventory.models import MedicineBatch
from app.modules.medicines.models import Medicine
from app.modules.sales.models import Sale, SaleItem


class AnalyticsRepository:
    """Read-only aggregates. Sales are NET of returns; cancelled sales are excluded."""

    def __init__(self, session: AsyncSession):
        self.session = session

    @staticmethod
    def _net_filters(org_id, branch_ids, start, end):
        f = [Sale.organization_id == org_id, Sale.branch_id.in_(branch_ids or [uuid.uuid4()]),
             Sale.status != "cancelled"]
        if start:
            f.append(Sale.sold_at >= start)
        if end:
            f.append(Sale.sold_at < end)
        return f

    async def totals(self, org_id, branch_ids, start: datetime | None, end: datetime | None):
        stmt = (select(func.coalesce(func.sum(SaleItem.line_total - SaleItem.returned_amount), 0),
                       func.coalesce(func.sum((SaleItem.quantity - SaleItem.returned_quantity) * SaleItem.unit_cost), 0),
                       func.coalesce(func.sum(SaleItem.quantity - SaleItem.returned_quantity), 0),
                       func.count(func.distinct(Sale.id)))
                .join(Sale, Sale.id == SaleItem.sale_id).where(*self._net_filters(org_id, branch_ids, start, end)))
        return (await self.session.execute(stmt)).one()

    async def by_medicine(self, org_id, branch_ids, start, end):
        rev = func.coalesce(func.sum(SaleItem.line_total - SaleItem.returned_amount), 0)
        cogs = func.coalesce(func.sum((SaleItem.quantity - SaleItem.returned_quantity) * SaleItem.unit_cost), 0)
        units = func.coalesce(func.sum(SaleItem.quantity - SaleItem.returned_quantity), 0)
        stmt = (select(SaleItem.medicine_id, Medicine.name, units, rev, cogs)
                .join(Sale, Sale.id == SaleItem.sale_id).join(Medicine, Medicine.id == SaleItem.medicine_id)
                .where(*self._net_filters(org_id, branch_ids, start, end))
                .group_by(SaleItem.medicine_id, Medicine.name).having(units > 0))
        return (await self.session.execute(stmt)).all()

    async def by_day(self, org_id, branch_ids, start, end, tz: str):
        day = func.date(func.timezone(tz, Sale.sold_at)).label("day")
        stmt = (select(day, func.coalesce(func.sum(SaleItem.line_total - SaleItem.returned_amount), 0),
                       func.coalesce(func.sum((SaleItem.quantity - SaleItem.returned_quantity) * SaleItem.unit_cost), 0),
                       func.count(func.distinct(Sale.id)))
                .join(Sale, Sale.id == SaleItem.sale_id).where(*self._net_filters(org_id, branch_ids, start, end))
                .group_by(day).order_by(day))
        return (await self.session.execute(stmt)).all()

    async def by_branch(self, org_id, branch_ids, start, end):
        stmt = (select(Sale.branch_id, func.coalesce(func.sum(SaleItem.line_total - SaleItem.returned_amount), 0),
                       func.coalesce(func.sum((SaleItem.quantity - SaleItem.returned_quantity) * SaleItem.unit_cost), 0),
                       func.coalesce(func.sum(SaleItem.quantity - SaleItem.returned_quantity), 0),
                       func.count(func.distinct(Sale.id)))
                .join(Sale, Sale.id == SaleItem.sale_id).where(*self._net_filters(org_id, branch_ids, start, end))
                .group_by(Sale.branch_id))
        return {r[0]: r[1:] for r in (await self.session.execute(stmt)).all()}

    async def branch_names(self, org_id, branch_ids) -> dict[uuid.UUID, str]:
        res = await self.session.execute(select(Branch.id, Branch.name).where(
            Branch.organization_id == org_id, Branch.id.in_(branch_ids or [uuid.uuid4()])))
        return {i: n for i, n in res}

    async def slow_moving_candidates(self, org_id, branch_ids, today: date, cutoff: datetime):
        """Stocked (saleable > 0) medicines with their last sale time and oldest in-stock batch date."""
        b = MedicineBatch
        stock = (select(b.branch_id.label("branch_id"), b.medicine_id.label("medicine_id"),
                        func.sum(b.current_quantity).label("qty"),
                        func.sum(b.current_quantity * b.purchase_price).label("cost"),
                        func.min(b.created_at).label("oldest_received"))
                 .where(b.organization_id == org_id, b.branch_id.in_(branch_ids or [uuid.uuid4()]),
                        b.current_quantity > 0, b.expiry_date >= today)
                 .group_by(b.branch_id, b.medicine_id).subquery())
        last = (select(Sale.branch_id.label("branch_id"), SaleItem.medicine_id.label("medicine_id"),
                       func.max(Sale.sold_at).label("last_sold"))
                .join(SaleItem, SaleItem.sale_id == Sale.id)
                .where(Sale.organization_id == org_id, Sale.status != "cancelled",
                       SaleItem.quantity > SaleItem.returned_quantity)
                .group_by(Sale.branch_id, SaleItem.medicine_id).subquery())
        stmt = (select(stock.c.branch_id, Branch.name, stock.c.medicine_id, Medicine.name, stock.c.qty, stock.c.cost,
                       stock.c.oldest_received, last.c.last_sold)
                .join(Branch, Branch.id == stock.c.branch_id).join(Medicine, Medicine.id == stock.c.medicine_id)
                .outerjoin(last, (last.c.branch_id == stock.c.branch_id) & (last.c.medicine_id == stock.c.medicine_id))
                .where(Medicine.is_active.is_(True))
                .order_by(stock.c.cost.desc()))
        return (await self.session.execute(stmt)).all()

    async def active_medicine_count(self, org_id) -> int:
        return (await self.session.execute(
            select(func.count(Medicine.id)).where(Medicine.organization_id == org_id, Medicine.is_active.is_(True))
        )).scalar_one()
