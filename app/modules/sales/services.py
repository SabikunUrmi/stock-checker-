import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.core.money import ZERO, q2
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.inventory.services import InventoryService
from app.modules.medicines.repositories import MedicineRepository
from app.modules.sales.models import Sale, SaleItem
from app.modules.sales.repositories import SaleRepository
from app.modules.sales.schemas import SaleCancel, SaleCreate, SaleReturn


def day_bounds(ctx: RequestContext, start: date | None, end: date | None):
    """Inclusive local dates -> [start, end) UTC-aware datetimes in the organization's timezone."""
    tz = ZoneInfo(ctx.timezone)
    s = datetime.combine(start, time.min, tzinfo=tz) if start else None
    e = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz) if end else None
    return s, e


class SalesService:
    def __init__(self, session: AsyncSession, repo: SaleRepository, inventory: InventoryService,
                 medicines: MedicineRepository, audit: AuditService):
        self.session, self.repo, self.inventory, self.medicines, self.audit = session, repo, inventory, medicines, audit

    # ---------------------------------------------------------------- views
    async def _views(self, headers) -> list[dict]:
        ids = [s.id for s, _ in headers]
        items: dict[uuid.UUID, list] = {}
        for it, mname, bno, exp in await self.repo.item_rows(ids):
            items.setdefault(it.sale_id, []).append({
                "id": it.id, "medicine_id": it.medicine_id, "medicine_name": mname, "batch_id": it.batch_id,
                "batch_number": bno, "expiry_date": exp, "quantity": it.quantity,
                "returned_quantity": it.returned_quantity, "unit_price": it.unit_price,
                "line_discount": it.line_discount, "line_total": it.line_total, "returned_amount": it.returned_amount})
        return [{
            "id": s.id, "sale_number": s.sale_number, "status": s.status, "branch_id": s.branch_id,
            "branch_name": bname, "payment_method": s.payment_method, "customer_name": s.customer_name,
            "notes": s.notes, "subtotal": s.subtotal, "discount_amount": s.discount_amount,
            "total_amount": s.total_amount, "refunded_amount": s.refunded_amount,
            "net_amount": q2(Decimal(s.total_amount) - Decimal(s.refunded_amount)), "sold_at": s.sold_at,
            "items": items.get(s.id, [])} for s, bname in headers]

    async def get(self, ctx: RequestContext, sale_id: uuid.UUID) -> dict:
        sale = await self.repo.get_sale(ctx.organization_id, sale_id)
        if sale is None:
            raise NotFoundError("Sale not found")
        ctx.ensure_branch(sale.branch_id)
        return (await self._views([await self.repo.header_row(ctx.organization_id, sale_id)]))[0]

    async def list(self, ctx: RequestContext, params: PageParams, branch_id=None, status=None, payment_method=None,
                   date_from: date | None = None, date_to: date | None = None):
        branches = ctx.resolve_branches(branch_id)
        start, end = day_bounds(ctx, date_from, date_to)
        rows, total = await self.repo.list_sales(ctx.organization_id, branches, params, status, payment_method,
                                                 start, end)
        return await self._views([tuple(r) for r in rows]), total

    # ---------------------------------------------------------------- create (POS)
    async def create_sale(self, ctx: RequestContext, data: SaleCreate, sold_at: datetime | None = None) -> dict:
        """Atomic: FEFO allocation, stock deduction, ledger rows and sale record commit together."""
        ctx.ensure_branch(data.branch_id)
        sold_at = sold_at or ctx.now()
        try:
            planned: list[tuple] = []  # (batch, qty, unit_price)
            for line in data.items:
                med = await self.medicines.get(ctx.organization_id, line.medicine_id)
                if med is None:
                    raise NotFoundError("Medicine not found")
                if not med.is_active:
                    raise BusinessRuleError(f"'{med.name}' is inactive and cannot be sold")
                allocation, shortfall = await self.inventory.allocate_fefo(
                    ctx, data.branch_id, line.medicine_id, line.quantity, lock=True)
                # Earlier lines may already have drawn from the same (locked, in-memory) batches.
                if shortfall > 0:
                    available = line.quantity - shortfall
                    raise BusinessRuleError(
                        f"Insufficient saleable stock for '{med.name}': requested {line.quantity}, "
                        f"available {available} (expired stock is excluded)")
                for batch, take in allocation:
                    price = line.unit_price if line.unit_price is not None else Decimal(batch.selling_price)
                    planned.append((batch, take, q2(price)))
                    batch_taken = take  # in-memory deduction so a repeated medicine line sees reduced stock
                    batch.current_quantity -= batch_taken

            # Roll the temporary in-memory deductions back; record_movement applies the real ones.
            for batch, take, _ in planned:
                batch.current_quantity += take

            subtotal = sum((q2(p * q) for _, q, p in planned), ZERO)
            discount = q2(data.discount_amount)
            if discount > subtotal:
                raise BusinessRuleError("Discount cannot exceed the sale subtotal")
            sale = await self.repo.add_sale(Sale(
                organization_id=ctx.organization_id, branch_id=data.branch_id,
                sale_number=f"S-{ctx.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}", status="completed",
                payment_method=data.payment_method, customer_name=data.customer_name, notes=data.notes,
                subtotal=subtotal, discount_amount=discount, total_amount=subtotal - discount,
                sold_at=sold_at, sold_by=ctx.user_id))

            remaining_discount = discount
            for idx, (batch, qty, price) in enumerate(planned):
                line_sub = q2(price * qty)
                if idx == len(planned) - 1:
                    line_disc = remaining_discount
                else:
                    line_disc = q2(discount * line_sub / subtotal) if subtotal else ZERO
                    line_disc = min(line_disc, remaining_discount, line_sub)
                remaining_discount -= line_disc
                self.repo.add_item(SaleItem(
                    sale_id=sale.id, medicine_id=batch.medicine_id, batch_id=batch.id, quantity=qty,
                    unit_price=price, unit_cost=batch.purchase_price, line_discount=line_disc,
                    line_total=line_sub - line_disc))
                self.inventory.record_movement(ctx, batch, -qty, "sale", reference_type="sale",
                                               reference_id=sale.id, occurred_at=sold_at)
            self.audit.record(ctx, "sale.create", "sale", sale.id,
                              {"sale_number": sale.sale_number, "total": sale.total_amount})
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise
        return await self.get(ctx, sale.id)

    # ---------------------------------------------------------------- cancel / return
    async def cancel_sale(self, ctx: RequestContext, sale_id: uuid.UUID, data: SaleCancel) -> dict:
        ctx.require_roles(*MANAGERS)
        try:
            sale = await self.repo.get_sale(ctx.organization_id, sale_id, lock=True)
            if sale is None:
                raise NotFoundError("Sale not found")
            ctx.ensure_branch(sale.branch_id)
            if sale.status != "completed":
                raise BusinessRuleError(
                    f"Only completed sales can be cancelled (status: {sale.status}); process returns instead")
            for item in await self.repo.items_models(sale.id, lock=True):
                batch = await self.inventory.lock_batch(ctx, item.batch_id)
                self.inventory.record_movement(ctx, batch, item.quantity, "sale_cancel", reference_type="sale",
                                               reference_id=sale.id, reason=data.reason, unit_cost=item.unit_cost)
            sale.status, sale.refunded_amount = "cancelled", sale.total_amount
            sale.cancelled_at = ctx.now()
            self.audit.record(ctx, "sale.cancel", "sale", sale.id, {"reason": data.reason})
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise
        return await self.get(ctx, sale_id)

    async def return_items(self, ctx: RequestContext, sale_id: uuid.UUID, data: SaleReturn) -> dict:
        ctx.require_roles(*MANAGERS)
        try:
            sale = await self.repo.get_sale(ctx.organization_id, sale_id, lock=True)
            if sale is None:
                raise NotFoundError("Sale not found")
            ctx.ensure_branch(sale.branch_id)
            if sale.status not in ("completed", "partially_returned"):
                raise BusinessRuleError(f"Sale with status '{sale.status}' cannot accept returns")
            items = {i.id: i for i in await self.repo.items_models(sale.id, lock=True)}
            refund_total = ZERO
            for line in data.items:
                item = items.get(line.sale_item_id)
                if item is None:
                    raise NotFoundError("Sale item not found")
                if line.quantity > item.quantity - item.returned_quantity:
                    raise BusinessRuleError(
                        f"Cannot return {line.quantity}: only {item.quantity - item.returned_quantity} remain "
                        "returnable on this item")
                if item.returned_quantity + line.quantity == item.quantity:
                    refund = q2(Decimal(item.line_total) - Decimal(item.returned_amount))  # exact remainder
                else:
                    refund = q2(Decimal(item.line_total) * line.quantity / item.quantity)
                item.returned_quantity += line.quantity
                item.returned_amount = q2(Decimal(item.returned_amount) + refund)
                refund_total += refund
                batch = await self.inventory.lock_batch(ctx, item.batch_id)
                self.inventory.record_movement(ctx, batch, line.quantity, "sale_return", reference_type="sale",
                                               reference_id=sale.id, reason=data.reason, unit_cost=item.unit_cost)
            sale.refunded_amount = q2(Decimal(sale.refunded_amount) + refund_total)
            all_returned = all(i.returned_quantity == i.quantity for i in items.values())
            sale.status = "returned" if all_returned else "partially_returned"
            self.audit.record(ctx, "sale.return", "sale", sale.id, {"refund": refund_total, "reason": data.reason})
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise
        return await self.get(ctx, sale_id)
