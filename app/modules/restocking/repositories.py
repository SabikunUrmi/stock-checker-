import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import MedicineBatch
from app.modules.sales.models import Sale, SaleItem


class RestockingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def units_sold(self, org_id, branch_ids, start: datetime) -> dict[tuple[uuid.UUID, uuid.UUID], int]:
        """Net units sold per (branch, medicine) since `start` (returns deducted, cancelled sales excluded)."""
        stmt = (select(Sale.branch_id, SaleItem.medicine_id, func.sum(SaleItem.quantity - SaleItem.returned_quantity))
                .join(Sale, Sale.id == SaleItem.sale_id)
                .where(Sale.organization_id == org_id, Sale.branch_id.in_(branch_ids or [uuid.uuid4()]),
                       Sale.status != "cancelled", Sale.sold_at >= start)
                .group_by(Sale.branch_id, SaleItem.medicine_id))
        return {(b, m): int(q) for b, m, q in (await self.session.execute(stmt)).all()}

    async def first_sale_at(self, org_id, branch_ids) -> dict[uuid.UUID, datetime]:
        res = await self.session.execute(
            select(Sale.branch_id, func.min(Sale.sold_at))
            .where(Sale.organization_id == org_id, Sale.branch_id.in_(branch_ids or [uuid.uuid4()]),
                   Sale.status != "cancelled").group_by(Sale.branch_id))
        return {b: t for b, t in res}

    async def latest_cost(self, org_id, medicine_ids) -> dict[uuid.UUID, Decimal]:
        """Purchase price of the most recently received batch, per medicine (fallback when no supplier price)."""
        if not medicine_ids:
            return {}
        res = await self.session.execute(
            select(MedicineBatch.medicine_id, MedicineBatch.purchase_price)
            .ext(distinct_on(MedicineBatch.medicine_id))
            .where(MedicineBatch.organization_id == org_id, MedicineBatch.medicine_id.in_(medicine_ids))
            .order_by(MedicineBatch.medicine_id, MedicineBatch.created_at.desc()))
        return {m: Decimal(p) for m, p in res}
