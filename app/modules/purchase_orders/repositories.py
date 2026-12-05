import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.branches.models import Branch
from app.modules.medicines.models import Medicine
from app.modules.purchase_orders.models import PurchaseOrder, PurchaseOrderItem, SupplierPayment
from app.modules.suppliers.models import Supplier

OPEN_STATUSES = ("submitted", "partially_received")


class PurchaseOrderRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_po(self, po: PurchaseOrder) -> PurchaseOrder:
        self.session.add(po)
        await self.session.flush()
        return po

    def add_item(self, item: PurchaseOrderItem) -> None:
        self.session.add(item)

    async def delete_items(self, po_id: uuid.UUID) -> None:
        for it in await self.items_models(po_id):
            await self.session.delete(it)
        await self.session.flush()

    async def get_po(self, org_id, po_id, lock: bool = False) -> PurchaseOrder | None:
        stmt = select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.organization_id == org_id)
        if lock:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def items_models(self, po_id, lock: bool = False) -> list[PurchaseOrderItem]:
        stmt = select(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po_id)
        if lock:
            stmt = stmt.with_for_update()
        return list((await self.session.execute(stmt)).scalars())

    async def item_rows(self, po_ids: list[uuid.UUID]):
        res = await self.session.execute(
            select(PurchaseOrderItem, Medicine.name).join(Medicine, Medicine.id == PurchaseOrderItem.medicine_id)
            .where(PurchaseOrderItem.purchase_order_id.in_(po_ids or [uuid.uuid4()])).order_by(Medicine.name))
        return res.all()

    async def header_rows(self, org_id, branch_ids, params: PageParams, status=None, supplier_id=None,
                          branch_id=None, open_only=False):
        stmt = (select(PurchaseOrder, Branch.name, Supplier.name)
                .join(Branch, Branch.id == PurchaseOrder.branch_id)
                .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
                .where(PurchaseOrder.organization_id == org_id,
                       PurchaseOrder.branch_id.in_(branch_ids or [uuid.uuid4()])))
        if status:
            stmt = stmt.where(PurchaseOrder.status == status)
        if open_only:
            stmt = stmt.where(PurchaseOrder.status.in_(OPEN_STATUSES))
        if supplier_id:
            stmt = stmt.where(PurchaseOrder.supplier_id == supplier_id)
        if branch_id:
            stmt = stmt.where(PurchaseOrder.branch_id == branch_id)
        return await paginate(self.session, stmt.order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id), params)

    async def header_row(self, org_id, po_id):
        res = await self.session.execute(
            select(PurchaseOrder, Branch.name, Supplier.name)
            .join(Branch, Branch.id == PurchaseOrder.branch_id).join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(PurchaseOrder.id == po_id, PurchaseOrder.organization_id == org_id))
        return res.first()

    async def add_payment(self, payment: SupplierPayment) -> SupplierPayment:
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def payments(self, po_id) -> list[SupplierPayment]:
        res = await self.session.execute(
            select(SupplierPayment).where(SupplierPayment.purchase_order_id == po_id)
            .order_by(SupplierPayment.paid_on, SupplierPayment.created_at))
        return list(res.scalars())

    async def paid_totals(self, po_ids: list[uuid.UUID]) -> dict[uuid.UUID, object]:
        res = await self.session.execute(
            select(SupplierPayment.purchase_order_id, func.coalesce(func.sum(SupplierPayment.amount), 0))
            .where(SupplierPayment.purchase_order_id.in_(po_ids or [uuid.uuid4()]))
            .group_by(SupplierPayment.purchase_order_id))
        return {pid: total for pid, total in res}

    async def pending_quantities(self, org_id, branch_ids, medicine_ids=None):
        """Units still to arrive on open purchase orders, per (branch, medicine)."""
        stmt = (select(PurchaseOrder.branch_id, PurchaseOrderItem.medicine_id,
                       func.sum(PurchaseOrderItem.ordered_quantity - PurchaseOrderItem.received_quantity))
                .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
                .where(PurchaseOrder.organization_id == org_id, PurchaseOrder.status.in_(OPEN_STATUSES),
                       PurchaseOrder.branch_id.in_(branch_ids or [uuid.uuid4()]))
                .group_by(PurchaseOrder.branch_id, PurchaseOrderItem.medicine_id))
        if medicine_ids:
            stmt = stmt.where(PurchaseOrderItem.medicine_id.in_(medicine_ids))
        return {(b, m): int(q) for b, m, q in (await self.session.execute(stmt)).all()}

    async def open_totals(self, org_id, branch_ids) -> tuple[int, object]:
        """(count, total value) of open (submitted / partially received) purchase orders."""
        res = await self.session.execute(
            select(func.count(PurchaseOrder.id), func.coalesce(func.sum(PurchaseOrder.total_amount), 0))
            .where(PurchaseOrder.organization_id == org_id, PurchaseOrder.status.in_(OPEN_STATUSES),
                   PurchaseOrder.branch_id.in_(branch_ids or [uuid.uuid4()])))
        n, total = res.one()
        return int(n), total
