import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.core.money import ZERO, q2
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.inventory.schemas import ReceiveStockRequest
from app.modules.inventory.services import InventoryService
from app.modules.medicines.repositories import MedicineRepository
from app.modules.purchase_orders.models import PurchaseOrder, PurchaseOrderItem, SupplierPayment
from app.modules.purchase_orders.repositories import PurchaseOrderRepository
from app.modules.purchase_orders.schemas import PaymentCreate, POCreate, POItemIn, POReceive, POUpdate
from app.modules.suppliers.repositories import SupplierRepository
from app.modules.suppliers.services import SupplierService


def _payment_status(total: Decimal, paid: Decimal) -> str:
    if paid <= 0:
        return "unpaid"
    return "paid" if paid >= total else "partial"


class PurchaseOrderService:
    def __init__(self, session: AsyncSession, repo: PurchaseOrderRepository, inventory: InventoryService,
                 suppliers: SupplierRepository, supplier_service: SupplierService, medicines: MedicineRepository,
                 audit: AuditService):
        self.session, self.repo, self.inventory = session, repo, inventory
        self.suppliers, self.supplier_service, self.medicines, self.audit = suppliers, supplier_service, medicines, audit

    # ---------------------------------------------------------------- helpers
    async def _validate_items(self, ctx: RequestContext, items: list[POItemIn]) -> None:
        for it in items:
            med = await self.medicines.get(ctx.organization_id, it.medicine_id)
            if med is None:
                raise NotFoundError("Medicine not found")
            if not med.is_active:
                raise BusinessRuleError(f"Medicine '{med.name}' is inactive")

    async def _views(self, ctx: RequestContext, headers) -> list[dict]:
        po_ids = [po.id for po, _, _ in headers]
        items: dict[uuid.UUID, list] = {}
        for it, mname in await self.repo.item_rows(po_ids):
            items.setdefault(it.purchase_order_id, []).append({
                "id": it.id, "medicine_id": it.medicine_id, "medicine_name": mname,
                "ordered_quantity": it.ordered_quantity, "received_quantity": it.received_quantity,
                "unit_price": it.unit_price, "line_total": q2(Decimal(it.unit_price) * it.ordered_quantity)})
        paid = await self.repo.paid_totals(po_ids)
        out = []
        for po, bname, sname in headers:
            total, p = q2(po.total_amount), q2(paid.get(po.id, 0))
            out.append({"id": po.id, "po_number": po.po_number, "status": po.status, "branch_id": po.branch_id,
                        "branch_name": bname, "supplier_id": po.supplier_id, "supplier_name": sname,
                        "order_date": po.order_date, "expected_date": po.expected_date, "notes": po.notes,
                        "total_amount": total, "paid_amount": p, "outstanding_amount": max(total - p, ZERO),
                        "payment_status": _payment_status(total, p), "items": items.get(po.id, []),
                        "created_at": po.created_at})
        return out

    async def _load(self, ctx: RequestContext, po_id: uuid.UUID, lock: bool = False) -> PurchaseOrder:
        po = await self.repo.get_po(ctx.organization_id, po_id, lock=lock)
        if po is None:
            raise NotFoundError("Purchase order not found")
        ctx.ensure_branch(po.branch_id)
        return po

    async def get(self, ctx: RequestContext, po_id: uuid.UUID) -> dict:
        await self._load(ctx, po_id)
        row = await self.repo.header_row(ctx.organization_id, po_id)
        return (await self._views(ctx, [row]))[0]

    async def list(self, ctx: RequestContext, params: PageParams, status=None, supplier_id=None, branch_id=None,
                   open_only=False):
        branches = ctx.resolve_branches(branch_id)
        rows, total = await self.repo.header_rows(ctx.organization_id, branches, params, status, supplier_id,
                                                  None, open_only)
        return await self._views(ctx, [tuple(r) for r in rows]), total

    # ---------------------------------------------------------------- create / edit
    async def create(self, ctx: RequestContext, data: POCreate) -> dict:
        ctx.require_roles(*MANAGERS)
        ctx.ensure_branch(data.branch_id)
        supplier = await self.suppliers.get(ctx.organization_id, data.supplier_id)
        if supplier is None:
            raise NotFoundError("Supplier not found")
        if not supplier.is_active:
            raise BusinessRuleError("Supplier is inactive")
        await self._validate_items(ctx, data.items)
        today = ctx.today()
        total = sum((q2(i.unit_price * i.quantity) for i in data.items), ZERO)
        po = await self.repo.add_po(PurchaseOrder(
            organization_id=ctx.organization_id, branch_id=data.branch_id, supplier_id=data.supplier_id,
            po_number=f"PO-{today:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}", status="draft", order_date=today,
            expected_date=data.expected_date, notes=data.notes, total_amount=total, created_by=ctx.user_id))
        for i in data.items:
            self.repo.add_item(PurchaseOrderItem(purchase_order_id=po.id, medicine_id=i.medicine_id,
                                                 ordered_quantity=i.quantity, unit_price=i.unit_price))
        self.audit.record(ctx, "purchase_order.create", "purchase_order", po.id,
                          {"po_number": po.po_number, "total": total, "items": len(data.items)})
        await self.session.commit()
        return await self.get(ctx, po.id)

    async def update(self, ctx: RequestContext, po_id: uuid.UUID, data: POUpdate) -> dict:
        ctx.require_roles(*MANAGERS)
        po = await self._load(ctx, po_id, lock=True)
        if po.status != "draft":
            raise BusinessRuleError("Only draft purchase orders can be edited")
        changes = data.model_dump(exclude_unset=True, exclude={"items"})
        for k, v in changes.items():
            setattr(po, k, v)
        if data.items is not None:
            await self._validate_items(ctx, data.items)
            await self.repo.delete_items(po.id)
            for i in data.items:
                self.repo.add_item(PurchaseOrderItem(purchase_order_id=po.id, medicine_id=i.medicine_id,
                                                     ordered_quantity=i.quantity, unit_price=i.unit_price))
            po.total_amount = sum((q2(i.unit_price * i.quantity) for i in data.items), ZERO)
        self.audit.record(ctx, "purchase_order.update", "purchase_order", po.id, {"changed": list(changes)})
        await self.session.commit()
        return await self.get(ctx, po.id)

    # ---------------------------------------------------------------- workflow
    async def submit(self, ctx: RequestContext, po_id: uuid.UUID) -> dict:
        ctx.require_roles(*MANAGERS)
        po = await self._load(ctx, po_id, lock=True)
        if po.status != "draft":
            raise BusinessRuleError(f"Only draft orders can be submitted (current status: {po.status})")
        po.status, po.submitted_at = "submitted", datetime.now(UTC)
        self.audit.record(ctx, "purchase_order.submit", "purchase_order", po.id)
        await self.session.commit()
        return await self.get(ctx, po.id)

    async def cancel(self, ctx: RequestContext, po_id: uuid.UUID) -> dict:
        ctx.require_roles(*MANAGERS)
        po = await self._load(ctx, po_id, lock=True)
        if po.status not in ("draft", "submitted"):
            raise BusinessRuleError(f"A {po.status.replace('_', ' ')} order cannot be cancelled")
        po.status, po.cancelled_at = "cancelled", datetime.now(UTC)
        self.audit.record(ctx, "purchase_order.cancel", "purchase_order", po.id)
        await self.session.commit()
        return await self.get(ctx, po.id)

    async def receive(self, ctx: RequestContext, po_id: uuid.UUID, data: POReceive) -> dict:
        """Goods receiving. Batch creation, ledger rows, item counters and PO status commit atomically."""
        ctx.require_roles(*MANAGERS)
        try:
            po = await self._load(ctx, po_id, lock=True)
            if po.status not in ("submitted", "partially_received"):
                raise BusinessRuleError(f"Goods can only be received against submitted orders (status: {po.status})")
            items = {i.id: i for i in await self.repo.items_models(po.id, lock=True)}
            seen: set[uuid.UUID] = set()
            for line in data.lines:
                item = items.get(line.item_id)
                if item is None:
                    raise NotFoundError("Purchase order item not found")
                outstanding = item.ordered_quantity - item.received_quantity
                if line.quantity > outstanding:
                    raise BusinessRuleError(f"Cannot receive {line.quantity}: only {outstanding} outstanding "
                                            f"for this item")
                await self.inventory.receive_stock(
                    ctx,
                    ReceiveStockRequest(branch_id=po.branch_id, medicine_id=item.medicine_id,
                                        supplier_id=po.supplier_id, batch_number=line.batch_number,
                                        manufacturing_date=line.manufacturing_date, expiry_date=line.expiry_date,
                                        purchase_price=item.unit_price, selling_price=line.selling_price,
                                        quantity=line.quantity),
                    commit=False, reference_type="purchase_order", reference_id=po.id)
                item.received_quantity += line.quantity
                if item.id not in seen:  # one price-history row per item per receipt
                    seen.add(item.id)
                    await self.supplier_service.record_price(ctx, po.supplier_id, item.medicine_id,
                                                             Decimal(item.unit_price), "purchase_order", po.id)
            fully = all(i.received_quantity >= i.ordered_quantity for i in items.values())
            po.status = "received" if fully else "partially_received"
            self.audit.record(ctx, "purchase_order.receive", "purchase_order", po.id,
                              {"status": po.status, "lines": len(data.lines)})
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise
        return await self.get(ctx, po.id)

    # ---------------------------------------------------------------- supplier payments
    async def add_payment(self, ctx: RequestContext, po_id: uuid.UUID, data: PaymentCreate) -> dict:
        ctx.require_roles(*MANAGERS)
        po = await self._load(ctx, po_id, lock=True)
        if po.status in ("draft", "cancelled"):
            raise BusinessRuleError("Payments can only be recorded against submitted or received orders")
        paid = q2((await self.repo.paid_totals([po.id])).get(po.id, 0))
        amount = q2(data.amount)
        if paid + amount > q2(po.total_amount):
            raise BusinessRuleError(
                f"Payment exceeds the order total: outstanding is {q2(po.total_amount) - paid}")
        await self.repo.add_payment(SupplierPayment(
            organization_id=ctx.organization_id, purchase_order_id=po.id, amount=amount, method=data.method,
            paid_on=data.paid_on or ctx.today(), reference=data.reference, created_by=ctx.user_id))
        self.audit.record(ctx, "purchase_order.payment", "purchase_order", po.id,
                          {"amount": amount, "method": data.method})
        await self.session.commit()
        return await self.get(ctx, po.id)

    async def list_payments(self, ctx: RequestContext, po_id: uuid.UUID):
        await self._load(ctx, po_id)
        return await self.repo.payments(po_id)
