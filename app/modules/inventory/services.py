import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.money import ZERO, q2
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.inventory.models import InventoryTransaction, MedicineBatch
from app.modules.inventory.repositories import InventoryRepository
from app.modules.inventory.schemas import AdjustRequest, ReceiveStockRequest, TransferRequest
from app.modules.medicines.repositories import MedicineRepository
from app.modules.suppliers.repositories import SupplierRepository


def batch_status(batch: MedicineBatch, today: date, warning_days: int) -> str:
    if batch.current_quantity == 0:
        return "depleted"
    if batch.expiry_date < today:
        return "expired"
    if batch.expiry_date <= today + timedelta(days=warning_days):
        return "near_expiry"
    return "ok"


def batch_view(batch: MedicineBatch, medicine_name: str, branch_name: str, ctx: RequestContext) -> dict:
    today = ctx.today()
    return {
        "id": batch.id, "branch_id": batch.branch_id, "branch_name": branch_name, "medicine_id": batch.medicine_id,
        "medicine_name": medicine_name, "supplier_id": batch.supplier_id, "batch_number": batch.batch_number,
        "manufacturing_date": batch.manufacturing_date, "expiry_date": batch.expiry_date,
        "purchase_price": batch.purchase_price, "selling_price": batch.selling_price,
        "initial_quantity": batch.initial_quantity, "current_quantity": batch.current_quantity,
        "status": batch_status(batch, today, ctx.expiry_warning_days),
        "days_to_expiry": (batch.expiry_date - today).days,
        "stock_value": q2(Decimal(batch.purchase_price) * batch.current_quantity),
    }


class InventoryService:
    def __init__(self, session: AsyncSession, repo: InventoryRepository, medicines: MedicineRepository,
                 suppliers: SupplierRepository, audit: AuditService):
        self.session, self.repo, self.medicines, self.suppliers, self.audit = session, repo, medicines, suppliers, audit

    # ------------------------------------------------------------------ core ledger primitive
    def record_movement(self, ctx: RequestContext, batch: MedicineBatch, delta: int, type_: str, *,
                        reference_type: str | None = None, reference_id: uuid.UUID | None = None,
                        reason: str | None = None, unit_cost=None, occurred_at: datetime | None = None) -> None:
        """The ONLY place a batch quantity changes. The batch row must already be locked by the caller.
        Writes the ledger row in the same transaction; refuses to go negative."""
        new_qty = batch.current_quantity + delta
        if new_qty < 0:
            raise BusinessRuleError(
                f"Insufficient stock in batch {batch.batch_number}: {batch.current_quantity} available, "
                f"{-delta} requested")
        batch.current_quantity = new_qty
        self.repo.add_transaction(InventoryTransaction(
            organization_id=ctx.organization_id, branch_id=batch.branch_id, medicine_id=batch.medicine_id,
            batch_id=batch.id, type=type_, quantity_delta=delta, quantity_after=new_qty,
            unit_cost=unit_cost if unit_cost is not None else batch.purchase_price,
            reference_type=reference_type, reference_id=reference_id, reason=reason, user_id=ctx.user_id,
            occurred_at=occurred_at or ctx.now()))

    async def lock_batch(self, ctx: RequestContext, batch_id: uuid.UUID) -> MedicineBatch:
        batch = await self.repo.get_batch(ctx.organization_id, batch_id, lock=True)
        if batch is None:
            raise NotFoundError("Batch not found")
        ctx.ensure_branch(batch.branch_id)
        return batch

    # ------------------------------------------------------------------ receiving
    async def receive_stock(self, ctx: RequestContext, data: ReceiveStockRequest, *, commit: bool = True,
                            reference_type: str | None = None, reference_id: uuid.UUID | None = None,
                            occurred_at: datetime | None = None, allow_past_expiry: bool = False) -> MedicineBatch:
        ctx.require_roles(*MANAGERS)
        ctx.ensure_branch(data.branch_id)
        medicine = await self.medicines.get(ctx.organization_id, data.medicine_id)
        if medicine is None:
            raise NotFoundError("Medicine not found")
        if not medicine.is_active:
            raise BusinessRuleError("Cannot receive stock of an inactive medicine")
        if data.supplier_id and await self.suppliers.get(ctx.organization_id, data.supplier_id) is None:
            raise NotFoundError("Supplier not found")
        if data.expiry_date < ctx.today() and not allow_past_expiry:
            raise BusinessRuleError("Cannot receive stock that has already expired")

        batch = await self.repo.find_batch(ctx.organization_id, data.branch_id, data.medicine_id,
                                           data.batch_number, lock=True)
        if batch is None:
            try:
                batch = await self.repo.add_batch(MedicineBatch(
                    organization_id=ctx.organization_id, branch_id=data.branch_id, medicine_id=data.medicine_id,
                    supplier_id=data.supplier_id, batch_number=data.batch_number,
                    manufacturing_date=data.manufacturing_date, expiry_date=data.expiry_date,
                    purchase_price=data.purchase_price, selling_price=data.selling_price,
                    initial_quantity=data.quantity, current_quantity=0,
                    **({"created_at": occurred_at} if occurred_at else {})))
            except IntegrityError:  # concurrent first-receipt of the same batch number
                await self.session.rollback()
                raise ConflictError("This batch was just created by another request; please retry") from None
        else:
            if batch.expiry_date != data.expiry_date:
                raise ConflictError(
                    f"Batch {data.batch_number} already exists with expiry {batch.expiry_date}; "
                    "use a different batch number if the expiry date differs")
            total_before = batch.current_quantity
            if total_before + data.quantity > 0:  # weighted-average cost keeps valuation exact
                batch.purchase_price = q2(
                    (Decimal(batch.purchase_price) * total_before + data.purchase_price * data.quantity)
                    / (total_before + data.quantity))
            batch.selling_price = data.selling_price
            batch.initial_quantity += data.quantity
            batch.supplier_id = data.supplier_id or batch.supplier_id
        self.record_movement(ctx, batch, data.quantity, "receive", reference_type=reference_type,
                             reference_id=reference_id, unit_cost=data.purchase_price, occurred_at=occurred_at)
        self.audit.record(ctx, "stock.receive", "batch", batch.id,
                          {"medicine_id": data.medicine_id, "branch_id": data.branch_id,
                           "batch_number": data.batch_number, "quantity": data.quantity})
        if commit:
            await self.session.commit()
        return batch

    # ------------------------------------------------------------------ adjustments
    async def adjust_stock(self, ctx: RequestContext, batch_id: uuid.UUID, data: AdjustRequest) -> MedicineBatch:
        ctx.require_roles(*MANAGERS)
        batch = await self.lock_batch(ctx, batch_id)
        self.record_movement(ctx, batch, data.quantity_delta, "adjustment", reason=data.reason)
        self.audit.record(ctx, "stock.adjust", "batch", batch.id,
                          {"delta": data.quantity_delta, "reason": data.reason, "after": batch.current_quantity})
        await self.session.commit()
        return batch

    # ------------------------------------------------------------------ transfers
    async def transfer_stock(self, ctx: RequestContext, batch_id: uuid.UUID, data: TransferRequest):
        ctx.require_roles(*MANAGERS)
        src = await self.lock_batch(ctx, batch_id)
        ctx.ensure_branch(data.to_branch_id)
        if data.to_branch_id == src.branch_id:
            raise BusinessRuleError("Source and destination branch must differ")
        if src.expiry_date < ctx.today():
            raise BusinessRuleError("Expired stock cannot be transferred")
        dest = await self.repo.find_batch(ctx.organization_id, data.to_branch_id, src.medicine_id,
                                          src.batch_number, lock=True)
        if dest is None:
            dest = await self.repo.add_batch(MedicineBatch(
                organization_id=ctx.organization_id, branch_id=data.to_branch_id, medicine_id=src.medicine_id,
                supplier_id=src.supplier_id, batch_number=src.batch_number,
                manufacturing_date=src.manufacturing_date, expiry_date=src.expiry_date,
                purchase_price=src.purchase_price, selling_price=src.selling_price,
                initial_quantity=data.quantity, current_quantity=0))
        else:
            if dest.expiry_date != src.expiry_date:
                raise ConflictError("Destination already holds this batch number with a different expiry date")
            dest.initial_quantity += data.quantity
        transfer_id = uuid.uuid4()
        self.record_movement(ctx, src, -data.quantity, "transfer_out", reference_type="transfer",
                             reference_id=transfer_id, reason=data.note)
        self.record_movement(ctx, dest, data.quantity, "transfer_in", reference_type="transfer",
                             reference_id=transfer_id, reason=data.note, unit_cost=src.purchase_price)
        self.audit.record(ctx, "stock.transfer", "batch", src.id,
                          {"to_branch_id": data.to_branch_id, "quantity": data.quantity, "transfer_id": transfer_id})
        await self.session.commit()
        return src, dest

    # ------------------------------------------------------------------ reads
    async def list_batches(self, ctx: RequestContext, params: PageParams, branch_id=None, medicine_id=None,
                           q=None, status=None, in_stock_only=False, warning_days: int | None = None):
        branches = ctx.resolve_branches(branch_id)
        rows, total = await self.repo.list_batches(ctx.organization_id, branches, params, ctx.today(),
                                                   warning_days or ctx.expiry_warning_days, medicine_id, q, status,
                                                   in_stock_only)
        return [batch_view(b, mn, bn, ctx) for b, mn, bn in rows], total

    async def get_batch(self, ctx: RequestContext, batch_id: uuid.UUID) -> dict:
        row = await self.repo.get_batch_row(ctx.organization_id, batch_id)
        if row is None:
            raise NotFoundError("Batch not found")
        ctx.ensure_branch(row[0].branch_id)
        return batch_view(*row, ctx)

    async def batch_view_for(self, ctx: RequestContext, batch_id: uuid.UUID) -> dict:
        return await self.get_batch(ctx, batch_id)

    async def list_transactions(self, ctx: RequestContext, params: PageParams, branch_id=None, medicine_id=None,
                                batch_id=None, type_=None):
        branches = ctx.resolve_branches(branch_id)
        rows, total = await self.repo.list_transactions(ctx.organization_id, branches, params, medicine_id,
                                                        batch_id, type_)
        items = []
        for tx, med_name, batch_no in rows:
            d = {c: getattr(tx, c) for c in ("id", "branch_id", "medicine_id", "batch_id", "type", "quantity_delta",
                                             "quantity_after", "unit_cost", "reference_type", "reference_id",
                                             "reason", "user_id", "occurred_at")}
            items.append({**d, "medicine_name": med_name, "batch_number": batch_no})
        return items, total

    async def stock_levels(self, ctx: RequestContext, branch_id=None, q=None, low_only=False, medicine_id=None):
        branches = ctx.resolve_branches(branch_id)
        rows = await self.repo.stock_levels(ctx.organization_id, branches, ctx.today(), medicine_id)
        out = []
        for bid, bname, mid, mname, min_stock, saleable, expired, sval, eval_ in rows:
            if q and q.lower() not in mname.lower():
                continue
            is_low = int(saleable) <= min_stock
            if low_only and not is_low:
                continue
            out.append({"branch_id": bid, "branch_name": bname, "medicine_id": mid, "medicine_name": mname,
                        "min_stock_threshold": min_stock, "saleable_quantity": int(saleable),
                        "expired_quantity": int(expired), "saleable_value": q2(sval), "expired_value": q2(eval_),
                        "is_low": is_low})
        return out

    async def valuation(self, ctx: RequestContext, branch_id=None) -> dict:
        branches = ctx.resolve_branches(branch_id)
        rows = await self.repo.valuation_by_branch(ctx.organization_id, branches, ctx.today())
        per = [{"branch_id": bid, "branch_name": name, "saleable_cost_value": q2(cost),
                "saleable_retail_value": q2(retail), "expired_cost_value": q2(exp),
                "saleable_units": int(su), "expired_units": int(eu)} for bid, name, cost, retail, exp, su, eu in rows]
        cost = sum((p["saleable_cost_value"] for p in per), ZERO)
        retail = sum((p["saleable_retail_value"] for p in per), ZERO)
        expired = sum((p["expired_cost_value"] for p in per), ZERO)
        return {"currency": ctx.currency, "as_of": ctx.today(), "saleable_cost_value": cost,
                "saleable_retail_value": retail, "expired_cost_value": expired,
                "potential_gross_margin": retail - cost, "branches": per}

    # ------------------------------------------------------------------ FEFO
    async def allocate_fefo(self, ctx: RequestContext, branch_id: uuid.UUID, medicine_id: uuid.UUID,
                            quantity: int, lock: bool = False):
        """Plan which batches to draw from (earliest expiry first, never expired). Returns (lines, shortfall)."""
        ctx.ensure_branch(branch_id)
        batches = await self.repo.fefo_batches(ctx.organization_id, branch_id, medicine_id, ctx.today(), lock=lock)
        remaining, lines = quantity, []
        for b in batches:
            if remaining <= 0:
                break
            if b.current_quantity <= 0:  # drained earlier in this same unit of work
                continue
            take = min(b.current_quantity, remaining)
            lines.append((b, take))
            remaining -= take
        return lines, remaining

    async def fefo_recommendation(self, ctx: RequestContext, branch_id, medicine_id, quantity: int) -> dict:
        if await self.medicines.get(ctx.organization_id, medicine_id) is None:
            raise NotFoundError("Medicine not found")
        lines, shortfall = await self.allocate_fefo(ctx, branch_id, medicine_id, quantity)
        return {"medicine_id": medicine_id, "branch_id": branch_id, "requested_quantity": quantity,
                "allocated_quantity": quantity - shortfall, "shortfall": shortfall,
                "lines": [{"batch_id": b.id, "batch_number": b.batch_number, "expiry_date": b.expiry_date,
                           "available_quantity": b.current_quantity, "allocate_quantity": t,
                           "selling_price": b.selling_price} for b, t in lines]}
