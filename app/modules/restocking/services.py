from datetime import datetime, time, timedelta
from decimal import ROUND_CEILING, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.money import ZERO, q2
from app.modules.inventory.services import InventoryService
from app.modules.purchase_orders.repositories import PurchaseOrderRepository
from app.modules.restocking.repositories import RestockingRepository
from app.modules.suppliers.repositories import SupplierRepository

URGENCY_RANK = {"critical": 0, "high": 1, "medium": 2, "none": 3}
MIN_HISTORY_DAYS = 14


def _ceil(x: Decimal) -> int:
    return int(x.to_integral_value(rounding=ROUND_CEILING))


def compute_recommendation(*, available: int, pending: int, min_stock: int, units_sold: int, observation_days: int,
                           lead_time: int, safety_days: int, cover_days: int) -> dict:
    """Pure, deterministic reorder maths. No I/O, no randomness, no seasonality assumptions."""
    avg = (Decimal(units_sold) / Decimal(observation_days)).quantize(Decimal("0.0001")) if observation_days else Decimal("0")
    days_left = (Decimal(available) / avg).quantize(Decimal("0.1")) if avg > 0 else None
    safety_stock = _ceil(avg * safety_days)
    lead_demand = _ceil(avg * lead_time)
    reorder_point = max(lead_demand + safety_stock, min_stock)
    cover_demand = _ceil(avg * cover_days)
    target = reorder_point + cover_demand
    position = available + pending
    suggested = max(target - position, 0) if position <= reorder_point else 0

    if suggested == 0:
        urgency = "none"
    elif available == 0 or (days_left is not None and days_left < lead_time):
        urgency = "critical"
    elif days_left is not None and days_left < lead_time + safety_days:
        urgency = "high"
    else:
        urgency = "medium"

    calc = [
        f"avg daily sales = {units_sold} units / {observation_days} days = {avg}" if observation_days
        else "avg daily sales = 0 (no sales history yet)",
        f"days of stock remaining = {available} / {avg} = {days_left}" if days_left is not None
        else "days of stock remaining = unknown (no recent sales)",
        f"safety stock = ceil({avg} x {safety_days} safety days) = {safety_stock}",
        f"reorder point = max(ceil({avg} x {lead_time} lead-time days) + {safety_stock}, minimum stock {min_stock}) = {reorder_point}",
        f"target level = reorder point {reorder_point} + ceil({avg} x {cover_days} cover days) = {target}",
        f"stock position = {available} available + {pending} on order = {position}",
        (f"position {position} <= reorder point {reorder_point}, so order {target} - {position} = {suggested}"
         if suggested else f"position {position} > reorder point {reorder_point}: no reorder needed"),
    ]
    return {"avg": avg, "days_left": days_left, "safety_stock": safety_stock, "reorder_point": reorder_point,
            "target": target, "suggested": suggested, "urgency": urgency, "calculation": calc}


class RestockingService:
    def __init__(self, session: AsyncSession, repo: RestockingRepository, inventory: InventoryService,
                 po_repo: PurchaseOrderRepository, suppliers: SupplierRepository):
        self.session, self.repo, self.inventory, self.po_repo, self.suppliers = session, repo, inventory, po_repo, suppliers

    async def evaluate(self, ctx: RequestContext, branch_id=None, lookback_days=None, cover_days=None,
                       safety_days=None) -> tuple[list[dict], dict]:
        """Evaluate every stocked (branch, medicine). Returns (all items, parameters used)."""
        lookback = lookback_days or ctx.restock_lookback_days
        cover = cover_days or ctx.restock_cover_days
        safety = ctx.safety_stock_days if safety_days is None else safety_days
        branches = ctx.resolve_branches(branch_id)
        today = ctx.today()
        tz = ZoneInfo(ctx.timezone)
        window_start = datetime.combine(today - timedelta(days=lookback - 1), time.min, tzinfo=tz)

        levels = await self.inventory.stock_levels(ctx, branch_id)
        med_ids = list({l["medicine_id"] for l in levels})
        sold = await self.repo.units_sold(ctx.organization_id, branches, window_start)
        first_sale = await self.repo.first_sale_at(ctx.organization_id, branches)
        pending = await self.po_repo.pending_quantities(ctx.organization_id, branches)
        supplier_info = await self.suppliers.lead_time_for_medicines(ctx.organization_id, med_ids)
        latest_cost = await self.repo.latest_cost(ctx.organization_id, med_ids)

        items = []
        for l in levels:
            key = (l["branch_id"], l["medicine_id"])
            fs = first_sale.get(l["branch_id"])
            obs = min(lookback, (today - fs.astimezone(tz).date()).days + 1) if fs else 0
            sup = supplier_info.get(l["medicine_id"])
            lead, lead_src = (sup[0], "supplier") if sup else (ctx.default_lead_time_days, "organization default")
            if sup:
                unit_cost, cost_src = sup[1], "supplier price"
            elif l["medicine_id"] in latest_cost:
                unit_cost, cost_src = latest_cost[l["medicine_id"]], "latest batch cost"
            else:
                unit_cost, cost_src = None, None
            r = compute_recommendation(
                available=l["saleable_quantity"], pending=pending.get(key, 0), min_stock=l["min_stock_threshold"],
                units_sold=sold.get(key, 0), observation_days=obs, lead_time=lead, safety_days=safety,
                cover_days=cover)
            items.append({
                "branch_id": l["branch_id"], "branch_name": l["branch_name"], "medicine_id": l["medicine_id"],
                "medicine_name": l["medicine_name"], "available_quantity": l["saleable_quantity"],
                "pending_po_quantity": pending.get(key, 0), "min_stock_threshold": l["min_stock_threshold"],
                "units_sold": sold.get(key, 0), "observation_days": obs, "avg_daily_sales": r["avg"],
                "days_of_stock_remaining": r["days_left"], "lead_time_days": lead, "lead_time_source": lead_src,
                "safety_stock": r["safety_stock"], "reorder_point": r["reorder_point"], "target_level": r["target"],
                "suggested_quantity": r["suggested"], "urgency": r["urgency"], "unit_cost": unit_cost,
                "cost_source": cost_src,
                "estimated_cost": q2(unit_cost * r["suggested"]) if unit_cost is not None and r["suggested"] else (
                    ZERO if r["suggested"] == 0 else None),
                "supplier_id": sup[2] if sup else None, "supplier_name": sup[3] if sup else None,
                "confidence": "ok" if obs >= MIN_HISTORY_DAYS else "low", "calculation": r["calculation"]})
        items.sort(key=lambda i: (URGENCY_RANK[i["urgency"]],
                                  i["days_of_stock_remaining"] if i["days_of_stock_remaining"] is not None else Decimal(10**9),
                                  i["medicine_name"]))
        return items, {"lookback": lookback, "cover": cover, "safety": safety}

    async def recommendations(self, ctx: RequestContext, branch_id=None, lookback_days=None, cover_days=None,
                              safety_days=None, include_ok: bool = False, limit: int | None = None) -> dict:
        items, p = await self.evaluate(ctx, branch_id, lookback_days, cover_days, safety_days)
        counts = {k: sum(1 for i in items if i["urgency"] == k) for k in ("critical", "high", "medium", "none")}
        shown = items if include_ok else [i for i in items if i["suggested_quantity"] > 0]
        if limit:
            shown = shown[:limit]
        return {
            "as_of": ctx.today(), "currency": ctx.currency, "lookback_days": p["lookback"], "cover_days": p["cover"],
            "safety_days": p["safety"], "items": shown, "counts": counts,
            "total_estimated_cost": sum((i["estimated_cost"] or ZERO for i in shown), ZERO),
            "notes": [
                "Demand = simple average of net daily sales over the observation window; no seasonal adjustment is "
                "applied because seasonality cannot be estimated reliably from a short history.",
                f"Recommendations with fewer than {MIN_HISTORY_DAYS} days of sales history are marked low confidence.",
                "Expired stock is excluded from available quantity; open purchase orders count as stock on order.",
                "Estimated cost is unavailable for medicines with no supplier price and no previous batch.",
            ]}

    async def stockout_risks(self, ctx: RequestContext, branch_id=None) -> list[dict]:
        items, _ = await self.evaluate(ctx, branch_id)
        return [i for i in items if i["urgency"] in ("critical", "high")]
