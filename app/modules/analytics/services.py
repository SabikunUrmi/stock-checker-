from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.money import ZERO, q2
from app.modules.analytics.repositories import AnalyticsRepository
from app.modules.expiry.services import ExpiryService
from app.modules.inventory.services import InventoryService
from app.modules.purchase_orders.repositories import PurchaseOrderRepository
from app.modules.purchase_orders.services import PurchaseOrderService
from app.modules.restocking.services import RestockingService
from app.modules.sales.services import day_bounds

SORTS = ("revenue", "gross_profit", "margin_pct", "units")


def _pct(part: Decimal, whole: Decimal) -> Decimal | None:
    return q2(part / whole * 100) if whole else None


def _totals(row) -> dict:
    revenue, cogs, units, count = Decimal(row[0]), Decimal(row[1]), int(row[2]), int(row[3])
    gp = revenue - cogs
    return {"revenue": q2(revenue), "cost_of_goods": q2(cogs), "gross_profit": q2(gp),
            "margin_pct": _pct(gp, revenue), "units_sold": units, "sales_count": count,
            "average_sale_value": q2(revenue / count) if count else None}


class AnalyticsService:
    def __init__(self, session: AsyncSession, repo: AnalyticsRepository, inventory: InventoryService,
                 expiry: ExpiryService, restocking: RestockingService, po_repo: PurchaseOrderRepository,
                 po_service: PurchaseOrderService):
        self.session, self.repo, self.inventory, self.expiry = session, repo, inventory, expiry
        self.restocking, self.po_repo, self.po_service = restocking, po_repo, po_service

    # ---------------------------------------------------------------- sales performance
    async def sales_performance(self, ctx: RequestContext, date_from: date | None = None, date_to: date | None = None,
                                branch_id=None, sort_by: str = "revenue", limit: int = 10) -> dict:
        if sort_by not in SORTS:
            sort_by = "revenue"
        date_to = date_to or ctx.today()
        date_from = date_from or date_to - timedelta(days=29)
        branches = ctx.resolve_branches(branch_id)
        start, end = day_bounds(ctx, date_from, date_to)
        totals = _totals(await self.repo.totals(ctx.organization_id, branches, start, end))
        meds = []
        for mid, name, units, rev, cogs in await self.repo.by_medicine(ctx.organization_id, branches, start, end):
            rev, cogs = Decimal(rev), Decimal(cogs)
            meds.append({"medicine_id": mid, "medicine_name": name, "units_sold": int(units), "revenue": q2(rev),
                         "cost_of_goods": q2(cogs), "gross_profit": q2(rev - cogs), "margin_pct": _pct(rev - cogs, rev)})
        key = {"revenue": "revenue", "gross_profit": "gross_profit", "units": "units_sold",
               "margin_pct": "margin_pct"}[sort_by]
        meds.sort(key=lambda m: (m[key] if m[key] is not None else Decimal("-1e12"), m["medicine_name"]), reverse=True)
        daily = [{"date": d, "revenue": q2(r), "gross_profit": q2(Decimal(r) - Decimal(c)), "sales_count": int(n)}
                 for d, r, c, n in await self.repo.by_day(ctx.organization_id, branches, start, end, ctx.timezone)]
        return {"currency": ctx.currency, "period": {"date_from": date_from, "date_to": date_to},
                "branch_id": branch_id, "totals": totals, "sort_by": sort_by, "top_medicines": meds[:limit],
                "daily": daily}

    async def _period_totals(self, ctx, branches, d1: date, d2: date) -> dict:
        start, end = day_bounds(ctx, d1, d2)
        return {"period": {"date_from": d1, "date_to": d2},
                "totals": _totals(await self.repo.totals(ctx.organization_id, branches, start, end))}

    async def compare_periods(self, ctx: RequestContext, branch_id=None) -> dict:
        """Month-to-date versus the same span of the previous month (and the full previous month)."""
        branches = ctx.resolve_branches(branch_id)
        today = ctx.today()
        first = today.replace(day=1)
        prev_last = first - timedelta(days=1)
        prev_first = prev_last.replace(day=1)
        same_end = min(prev_first + timedelta(days=today.day - 1), prev_last)
        cur = await self._period_totals(ctx, branches, first, today)
        same = await self._period_totals(ctx, branches, prev_first, same_end)
        full = await self._period_totals(ctx, branches, prev_first, prev_last)
        c, p = cur["totals"], same["totals"]
        change = {
            "revenue_change": c["revenue"] - p["revenue"], "revenue_change_pct": _pct(c["revenue"] - p["revenue"], p["revenue"]),
            "gross_profit_change": c["gross_profit"] - p["gross_profit"],
            "gross_profit_change_pct": _pct(c["gross_profit"] - p["gross_profit"], p["gross_profit"]),
            "units_change": c["units_sold"] - p["units_sold"], "sales_count_change": c["sales_count"] - p["sales_count"]}
        return {"currency": ctx.currency, "current": cur, "previous_same_span": same, "previous_full_month": full,
                "change_vs_same_span": change,
                "note": "Current = month to date. The like-for-like comparison uses the same number of days of the previous month. "
                        "Percentage change is null when the earlier period had no sales."}

    # ---------------------------------------------------------------- slow-moving stock
    async def slow_moving(self, ctx: RequestContext, days: int | None = None, branch_id=None) -> dict:
        days = days or ctx.slow_moving_days
        branches = ctx.resolve_branches(branch_id)
        now = ctx.now()
        cutoff = now - timedelta(days=days)
        rows = await self.repo.slow_moving_candidates(ctx.organization_id, branches, ctx.today(), cutoff)
        items = []
        for bid, bname, mid, mname, qty, cost, oldest, last_sold in rows:
            if oldest > cutoff or (last_sold is not None and last_sold >= cutoff):
                continue  # recently stocked or recently sold -> not slow-moving
            items.append({"branch_id": bid, "branch_name": bname, "medicine_id": mid, "medicine_name": mname,
                          "units_in_stock": int(qty), "tied_up_cost": q2(cost), "last_sold_at": last_sold,
                          "days_since_last_sale": (now - last_sold).days if last_sold else None,
                          "days_in_stock": (now - oldest).days})
        return {"currency": ctx.currency, "days": days, "items": items,
                "total_tied_up_cost": sum((i["tied_up_cost"] for i in items), ZERO),
                "note": f"Slow-moving = saleable stock on hand, no sale in the last {days} days, and the oldest in-stock "
                        "batch was received more than that many days ago. Tied-up cost = quantity x purchase price."}

    # ---------------------------------------------------------------- branches
    async def compare_branches(self, ctx: RequestContext, date_from=None, date_to=None) -> dict:
        date_to = date_to or ctx.today()
        date_from = date_from or date_to - timedelta(days=29)
        branches = ctx.resolve_branches(None)
        start, end = day_bounds(ctx, date_from, date_to)
        sales = await self.repo.by_branch(ctx.organization_id, branches, start, end)
        names = await self.repo.branch_names(ctx.organization_id, branches)
        val = {v["branch_id"]: v for v in (await self.inventory.valuation(ctx))["branches"]}
        levels = await self.inventory.stock_levels(ctx)
        evaluated, _ = await self.restocking.evaluate(ctx)
        out = []
        for bid in branches:
            rev, cogs, units, count = sales.get(bid, (0, 0, 0, 0))
            rev, cogs = Decimal(rev), Decimal(cogs)
            risks = [i for i in evaluated if i["branch_id"] == bid and i["urgency"] in ("critical", "high")]
            out.append({
                "branch_id": bid, "branch_name": names.get(bid, ""), "revenue": q2(rev), "gross_profit": q2(rev - cogs),
                "margin_pct": _pct(rev - cogs, rev), "sales_count": int(count), "units_sold": int(units),
                "inventory_cost_value": val.get(bid, {}).get("saleable_cost_value", ZERO),
                "expired_cost_value": val.get(bid, {}).get("expired_cost_value", ZERO),
                "low_stock_count": sum(1 for l in levels if l["branch_id"] == bid and l["is_low"]),
                "stockout_risk_count": len(risks), "critical_count": sum(1 for i in risks if i["urgency"] == "critical")})
        out.sort(key=lambda b: b["branch_name"])
        worst = max(out, key=lambda b: (b["critical_count"], b["stockout_risk_count"]), default=None)
        return {"currency": ctx.currency, "period": {"date_from": date_from, "date_to": date_to}, "branches": out,
                "highest_stockout_risk_branch": worst["branch_name"] if worst and worst["stockout_risk_count"] else None,
                "note": "Stockout risk counts medicines whose days of stock remaining is shorter than supplier lead time "
                        "(critical) or lead time plus safety days (high), or that are out of stock."}

    # ---------------------------------------------------------------- dashboard
    async def dashboard(self, ctx: RequestContext, branch_id=None) -> dict:
        branches = ctx.resolve_branches(branch_id)
        today = ctx.today()
        val = await self.inventory.valuation(ctx, branch_id)
        levels = await self.inventory.stock_levels(ctx, branch_id)
        expiry = await self.expiry.dashboard(ctx, branch_id)
        risks = await self.restocking.stockout_risks(ctx, branch_id)
        start, end = day_bounds(ctx, today, today)
        today_totals = _totals(await self.repo.totals(ctx.organization_id, branches, start, end))
        perf14 = await self.sales_performance(ctx, today - timedelta(days=13), today, branch_id, limit=0)
        perf30 = await self.sales_performance(ctx, today - timedelta(days=29), today, branch_id, limit=5)
        pending_count, pending_value = await self.po_repo.open_totals(ctx.organization_id, branches)
        return {
            "currency": ctx.currency, "as_of": today, "total_inventory_value": val["saleable_cost_value"],
            "total_active_medicines": await self.repo.active_medicine_count(ctx.organization_id),
            "low_stock_products": sum(1 for l in levels if l["is_low"]),
            "near_expiry_batches": expiry["near_expiry_batches"], "expired_inventory_value": val["expired_cost_value"],
            "todays_sales": today_totals["revenue"], "todays_sales_count": today_totals["sales_count"],
            "pending_purchase_orders": pending_count, "pending_purchase_order_value": q2(pending_value),
            "stockout_risks": len(risks), "sales_last_14_days": perf14["daily"], "top_medicines_30d": perf30["top_medicines"]}
