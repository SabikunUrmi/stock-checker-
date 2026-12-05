import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import BusinessRuleError
from app.core.money import ZERO, q2
from app.core.pagination import PageParams
from app.modules.audit.services import AuditService
from app.modules.expiry.repositories import ExpiryRepository, bucket_edges
from app.modules.expiry.schemas import RemoveExpiredRequest, SupplierReturnRequest
from app.modules.inventory.services import InventoryService


class ExpiryService:
    def __init__(self, session: AsyncSession, repo: ExpiryRepository, inventory: InventoryService,
                 audit: AuditService):
        self.session, self.repo, self.inventory, self.audit = session, repo, inventory, audit

    async def dashboard(self, ctx: RequestContext, branch_id=None, warning_days: int | None = None) -> dict:
        warning = warning_days or ctx.expiry_warning_days
        branches = ctx.resolve_branches(branch_id)
        totals = await self.repo.bucket_totals(ctx.organization_id, branches, ctx.today(), warning)
        edges = bucket_edges(warning)
        spec = [("expired", "Expired")]
        prev = -1
        for e in edges:
            spec.append((f"d{e}", f"{prev + 1}-{e} days" if prev >= 0 else f"0-{e} days"))
            prev = e
        spec.append(("later", f"More than {warning} days"))
        buckets = []
        for key, label in spec:
            n, units, cost, retail = totals.get(key, (0, 0, 0, 0))
            buckets.append({"key": key, "label": label, "batches": int(n), "units": int(units),
                            "cost_exposure": q2(cost), "retail_value": q2(retail)})
        near = [b for b in buckets if b["key"] not in ("expired", "later")]
        exp = buckets[0]
        return {
            "currency": ctx.currency, "as_of": ctx.today(), "warning_days": warning,
            "expired_batches": exp["batches"], "expired_units": exp["units"],
            "expired_cost_exposure": exp["cost_exposure"],
            "near_expiry_batches": sum(b["batches"] for b in near),
            "near_expiry_units": sum(b["units"] for b in near),
            "near_expiry_cost_exposure": sum((b["cost_exposure"] for b in near), ZERO),
            "buckets": buckets,
        }

    async def list_batches(self, ctx: RequestContext, params: PageParams, status: str, branch_id=None,
                           within_days: int | None = None):
        """Batch-wise expiry report. status: 'expired' or 'near_expiry' (optionally within N days)."""
        return await self.inventory.list_batches(ctx, params, branch_id=branch_id, status=status,
                                                 warning_days=within_days)

    async def remove_expired(self, ctx: RequestContext, batch_id: uuid.UUID, data: RemoveExpiredRequest) -> dict:
        ctx.require_roles(*MANAGERS)
        batch = await self.inventory.lock_batch(ctx, batch_id)
        if batch.expiry_date >= ctx.today():
            raise BusinessRuleError("Only expired batches can be removed from stock")
        qty = data.quantity or batch.current_quantity
        if batch.current_quantity == 0:
            raise BusinessRuleError("This batch has no remaining stock")
        cost = q2(Decimal(batch.purchase_price) * qty)
        self.inventory.record_movement(ctx, batch, -qty, "expiry_removal",
                                       reason=data.reason or "Expired stock removed")
        self.audit.record(ctx, "expiry.remove", "batch", batch.id, {"quantity": qty, "cost_value": cost})
        await self.session.commit()
        return {"action": "expiry_removal", "quantity": qty, "cost_value": cost,
                "batch": await self.inventory.get_batch(ctx, batch_id)}

    async def return_to_supplier(self, ctx: RequestContext, batch_id: uuid.UUID, data: SupplierReturnRequest) -> dict:
        ctx.require_roles(*MANAGERS)
        batch = await self.inventory.lock_batch(ctx, batch_id)
        if batch.supplier_id is None:
            raise BusinessRuleError("This batch has no supplier on record, so it cannot be returned to one")
        cost = q2(Decimal(batch.purchase_price) * data.quantity)
        self.inventory.record_movement(ctx, batch, -data.quantity, "supplier_return", reason=data.reason,
                                       reference_type="supplier", reference_id=batch.supplier_id)
        self.audit.record(ctx, "expiry.supplier_return", "batch", batch.id,
                          {"quantity": data.quantity, "supplier_id": batch.supplier_id, "cost_value": cost})
        await self.session.commit()
        return {"action": "supplier_return", "quantity": data.quantity, "cost_value": cost,
                "batch": await self.inventory.get_batch(ctx, batch_id)}
