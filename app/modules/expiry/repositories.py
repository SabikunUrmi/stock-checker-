import uuid
from datetime import date, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inventory.models import MedicineBatch


def bucket_edges(warning_days: int) -> list[int]:
    return sorted({e for e in (30, 60, 90) if e < warning_days} | {warning_days})


class ExpiryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def bucket_totals(self, org_id: uuid.UUID, branch_ids: list[uuid.UUID], today: date, warning_days: int):
        """Aggregate non-empty batches into expired / 0-30 / 31-60 ... / later buckets."""
        b = MedicineBatch
        edges = bucket_edges(warning_days)
        whens = [(b.expiry_date < today, "expired")]
        for e in edges:
            whens.append((b.expiry_date <= today + timedelta(days=e), f"d{e}"))
        bucket = case(*whens, else_="later").label("bucket")
        stmt = (select(bucket, func.count(b.id), func.coalesce(func.sum(b.current_quantity), 0),
                       func.coalesce(func.sum(b.current_quantity * b.purchase_price), 0),
                       func.coalesce(func.sum(b.current_quantity * b.selling_price), 0))
                .where(b.organization_id == org_id, b.branch_id.in_(branch_ids or [uuid.uuid4()]),
                       b.current_quantity > 0)
                .group_by(bucket))
        return {row[0]: row[1:] for row in (await self.session.execute(stmt)).all()}
