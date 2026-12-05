import uuid
from datetime import date, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.branches.models import Branch
from app.modules.inventory.models import InventoryTransaction, MedicineBatch
from app.modules.medicines.models import Medicine


class InventoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ---- writes ----
    async def add_batch(self, batch: MedicineBatch) -> MedicineBatch:
        self.session.add(batch)
        await self.session.flush()
        return batch

    def add_transaction(self, tx: InventoryTransaction) -> None:
        self.session.add(tx)

    # ---- single batch lookups (optionally row-locked) ----
    async def get_batch(self, org_id: uuid.UUID, batch_id: uuid.UUID, lock: bool = False) -> MedicineBatch | None:
        stmt = select(MedicineBatch).where(MedicineBatch.id == batch_id, MedicineBatch.organization_id == org_id)
        if lock:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def find_batch(self, org_id, branch_id, medicine_id, batch_number, lock: bool = False):
        stmt = select(MedicineBatch).where(
            MedicineBatch.organization_id == org_id, MedicineBatch.branch_id == branch_id,
            MedicineBatch.medicine_id == medicine_id, MedicineBatch.batch_number == batch_number)
        if lock:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def fefo_batches(self, org_id, branch_id, medicine_id, today: date, lock: bool = False):
        """Saleable batches (not expired, quantity > 0) ordered First-Expiry-First-Out."""
        stmt = (select(MedicineBatch)
                .where(MedicineBatch.organization_id == org_id, MedicineBatch.branch_id == branch_id,
                       MedicineBatch.medicine_id == medicine_id, MedicineBatch.current_quantity > 0,
                       MedicineBatch.expiry_date >= today)
                .order_by(MedicineBatch.expiry_date, MedicineBatch.created_at, MedicineBatch.id))
        if lock:
            stmt = stmt.with_for_update()
        return list((await self.session.execute(stmt)).scalars())

    # ---- listings ----
    async def list_batches(self, org_id, branch_ids, params: PageParams, today: date, warning_days: int,
                           medicine_id=None, q=None, status=None, in_stock_only=False):
        stmt = (select(MedicineBatch, Medicine.name, Branch.name)
                .join(Medicine, Medicine.id == MedicineBatch.medicine_id)
                .join(Branch, Branch.id == MedicineBatch.branch_id)
                .where(MedicineBatch.organization_id == org_id, MedicineBatch.branch_id.in_(branch_ids or [uuid.uuid4()])))
        if medicine_id:
            stmt = stmt.where(MedicineBatch.medicine_id == medicine_id)
        if q:
            like = "%" + q.strip().replace("%", r"\%").replace("_", r"\_") + "%"
            stmt = stmt.where(or_(Medicine.name.ilike(like), MedicineBatch.batch_number.ilike(like),
                                  Medicine.generic_name.ilike(like)))
        if in_stock_only:
            stmt = stmt.where(MedicineBatch.current_quantity > 0)
        if status == "expired":
            stmt = stmt.where(MedicineBatch.current_quantity > 0, MedicineBatch.expiry_date < today)
        elif status == "near_expiry":
            stmt = stmt.where(MedicineBatch.current_quantity > 0, MedicineBatch.expiry_date >= today,
                              MedicineBatch.expiry_date <= today + timedelta(days=warning_days))
        elif status == "ok":
            stmt = stmt.where(MedicineBatch.current_quantity > 0,
                              MedicineBatch.expiry_date > today + timedelta(days=warning_days))
        elif status == "depleted":
            stmt = stmt.where(MedicineBatch.current_quantity == 0)
        stmt = stmt.order_by(MedicineBatch.expiry_date, Medicine.name, MedicineBatch.id)
        return await paginate(self.session, stmt, params)

    async def get_batch_row(self, org_id, batch_id):
        res = await self.session.execute(
            select(MedicineBatch, Medicine.name, Branch.name)
            .join(Medicine, Medicine.id == MedicineBatch.medicine_id)
            .join(Branch, Branch.id == MedicineBatch.branch_id)
            .where(MedicineBatch.id == batch_id, MedicineBatch.organization_id == org_id))
        return res.first()

    async def list_transactions(self, org_id, branch_ids, params: PageParams, medicine_id=None, batch_id=None,
                                type_=None, reference_id=None):
        stmt = (select(InventoryTransaction, Medicine.name, MedicineBatch.batch_number)
                .join(Medicine, Medicine.id == InventoryTransaction.medicine_id)
                .join(MedicineBatch, MedicineBatch.id == InventoryTransaction.batch_id)
                .where(InventoryTransaction.organization_id == org_id,
                       InventoryTransaction.branch_id.in_(branch_ids or [uuid.uuid4()])))
        if medicine_id:
            stmt = stmt.where(InventoryTransaction.medicine_id == medicine_id)
        if batch_id:
            stmt = stmt.where(InventoryTransaction.batch_id == batch_id)
        if type_:
            stmt = stmt.where(InventoryTransaction.type == type_)
        if reference_id:
            stmt = stmt.where(InventoryTransaction.reference_id == reference_id)
        stmt = stmt.order_by(InventoryTransaction.occurred_at.desc(), InventoryTransaction.created_at.desc(),
                             InventoryTransaction.id)
        return await paginate(self.session, stmt, params)

    # ---- aggregates ----
    async def stock_levels(self, org_id, branch_ids, today: date, medicine_id=None):
        """One row per (branch, medicine) that has ever been stocked: saleable vs expired quantities and values."""
        b = MedicineBatch
        live = b.expiry_date >= today
        stmt = (select(
            b.branch_id, Branch.name, b.medicine_id, Medicine.name, Medicine.min_stock_threshold,
            func.coalesce(func.sum(case((live, b.current_quantity), else_=0)), 0),
            func.coalesce(func.sum(case((~live, b.current_quantity), else_=0)), 0),
            func.coalesce(func.sum(case((live, b.current_quantity * b.purchase_price), else_=0)), 0),
            func.coalesce(func.sum(case((~live, b.current_quantity * b.purchase_price), else_=0)), 0))
            .join(Medicine, Medicine.id == b.medicine_id).join(Branch, Branch.id == b.branch_id)
            .where(b.organization_id == org_id, b.branch_id.in_(branch_ids or [uuid.uuid4()]),
                   Medicine.is_active.is_(True))
            .group_by(b.branch_id, Branch.name, b.medicine_id, Medicine.name, Medicine.min_stock_threshold)
            .order_by(Medicine.name, Branch.name))
        if medicine_id:
            stmt = stmt.where(b.medicine_id == medicine_id)
        return (await self.session.execute(stmt)).all()

    async def valuation_by_branch(self, org_id, branch_ids, today: date):
        """One row per accessible branch (zeros for branches with no stock)."""
        b = MedicineBatch
        live = b.expiry_date >= today
        stmt = (select(
            Branch.id, Branch.name,
            func.coalesce(func.sum(case((live, b.current_quantity * b.purchase_price), else_=0)), 0),
            func.coalesce(func.sum(case((live, b.current_quantity * b.selling_price), else_=0)), 0),
            func.coalesce(func.sum(case((~live, b.current_quantity * b.purchase_price), else_=0)), 0),
            func.coalesce(func.sum(case((live, b.current_quantity), else_=0)), 0),
            func.coalesce(func.sum(case((~live, b.current_quantity), else_=0)), 0))
            .select_from(Branch).outerjoin(b, and_(b.branch_id == Branch.id, b.organization_id == org_id))
            .where(Branch.organization_id == org_id, Branch.id.in_(branch_ids or [uuid.uuid4()]))
            .group_by(Branch.id, Branch.name).order_by(Branch.name))
        return (await self.session.execute(stmt)).all()
