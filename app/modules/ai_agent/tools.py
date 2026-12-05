"""Database-backed tools the LLM may call. Each tool: a Pydantic input schema, argument validation,
the caller's RequestContext (tenant + branch authorisation), a call into the existing service layer and a
JSON-safe structured result. The LLM never sees SQL and cannot choose a tenant."""
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError

from app.core.context import RequestContext
from app.core.exceptions import AppError, BusinessRuleError
from app.core.pagination import PageParams
from app.integrations.llm.base import ToolSpec

logger = logging.getLogger(__name__)
MAX_LIST = 50


def jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return jsonable(value.model_dump())
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in list(value)[:MAX_LIST * 2]]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (uuid.UUID, Enum)):
        return str(value.value if isinstance(value, Enum) else value)
    return value


async def resolve_branch(ctx: RequestContext, services, branch: str | None) -> uuid.UUID | None:
    """Accept a branch name or id, restricted to branches this user may access."""
    if not branch:
        return None
    allowed = await services.branches.list(ctx)
    try:
        wanted = uuid.UUID(branch)
        match = [b for b in allowed if b.id == wanted]
    except ValueError:
        match = [b for b in allowed if b.name.lower() == branch.strip().lower()] or \
                [b for b in allowed if branch.strip().lower() in b.name.lower()]
    if len(match) == 1:
        return match[0].id
    names = ", ".join(b.name for b in allowed) or "none"
    raise BusinessRuleError(f"Branch '{branch}' was not found among your accessible branches. Available: {names}")


# ----------------------------------------------------------------------------- input schemas
class _Branch(BaseModel):
    branch: str | None = Field(None, description="Branch name. Omit to cover every branch the user can access.")


class LowStockArgs(_Branch):
    limit: int = Field(20, ge=1, le=50, description="Maximum number of medicines to return.")


class ExpiringArgs(_Branch):
    days: int = Field(30, ge=1, le=365, description="Look-ahead window in days for near-expiry batches.")
    include_expired: bool = Field(True, description="Also report batches that have already expired.")
    limit: int = Field(15, ge=1, le=50)


class ValuationArgs(_Branch):
    pass


class SalesArgs(_Branch):
    date_from: date | None = Field(None, description="Start date (YYYY-MM-DD). Default: 30 days ago.")
    date_to: date | None = Field(None, description="End date inclusive (YYYY-MM-DD). Default: today.")
    sort_by: str = Field("revenue", pattern="^(revenue|gross_profit|margin_pct|units)$",
                         description="Ranking for top medicines. Use gross_profit or margin_pct for 'highest margin'.")
    limit: int = Field(10, ge=1, le=50)
    compare_with_previous_month: bool = Field(
        False, description="If true, ignore dates and compare month-to-date with the previous month instead.")


class SlowMovingArgs(_Branch):
    days: int | None = Field(None, ge=1, le=730, description="No sale within this many days. Default: organization setting.")
    limit: int = Field(20, ge=1, le=50)


class RestockArgs(_Branch):
    lookback_days: int | None = Field(None, ge=7, le=365, description="Sales history window used for average demand.")
    cover_days: int | None = Field(None, ge=1, le=180,
                                   description="Days of demand the order should cover (e.g. 7 for 'next week').")
    limit: int = Field(8, ge=1, le=30)


class PendingPOArgs(_Branch):
    limit: int = Field(20, ge=1, le=50)


class BranchCompareArgs(BaseModel):
    date_from: date | None = Field(None, description="Start date (YYYY-MM-DD). Default: 30 days ago.")
    date_to: date | None = Field(None, description="End date inclusive (YYYY-MM-DD). Default: today.")


class KnowledgeArgs(BaseModel):
    query: str = Field(min_length=2, max_length=500, description="What to look up in the pharmacy's uploaded documents (SOPs, policies).")


# ----------------------------------------------------------------------------- handlers
async def _low_stock(ctx, services, a: LowStockArgs):
    bid = await resolve_branch(ctx, services, a.branch)
    rows = await services.inventory.stock_levels(ctx, bid, low_only=True)
    rows.sort(key=lambda r: (r["saleable_quantity"] - r["min_stock_threshold"], r["medicine_name"]))
    return {"count": len(rows), "shown": min(len(rows), a.limit), "items": rows[:a.limit],
            "definition": "Low stock = saleable (non-expired) quantity at or below the medicine's minimum stock threshold."}


async def _expiring(ctx, services, a: ExpiringArgs):
    bid = await resolve_branch(ctx, services, a.branch)
    dash = await services.expiry.dashboard(ctx, bid, warning_days=a.days)
    page = PageParams(1, a.limit)
    near, _ = await services.expiry.list_batches(ctx, page, "near_expiry", bid, within_days=a.days)
    out = {"window_days": a.days, "near_expiry": {
        "batches": dash["near_expiry_batches"], "units": dash["near_expiry_units"],
        "cost_exposure": dash["near_expiry_cost_exposure"], "items": near}, "currency": dash["currency"]}
    if a.include_expired:
        exp, _ = await services.expiry.list_batches(ctx, page, "expired", bid)
        out["expired"] = {"batches": dash["expired_batches"], "units": dash["expired_units"],
                          "cost_exposure": dash["expired_cost_exposure"], "items": exp}
    out["note"] = "Cost exposure = remaining quantity x purchase price. Expired stock is not saleable."
    return out


async def _valuation(ctx, services, a: ValuationArgs):
    return await services.inventory.valuation(ctx, await resolve_branch(ctx, services, a.branch))


async def _sales(ctx, services, a: SalesArgs):
    bid = await resolve_branch(ctx, services, a.branch)
    if a.compare_with_previous_month:
        return await services.analytics.compare_periods(ctx, bid)
    return await services.analytics.sales_performance(ctx, a.date_from, a.date_to, bid, a.sort_by, a.limit)


async def _slow(ctx, services, a: SlowMovingArgs):
    r = await services.analytics.slow_moving(ctx, a.days, await resolve_branch(ctx, services, a.branch))
    total = len(r["items"])
    return {**r, "items": r["items"][:a.limit], "total_items": total}


async def _restock(ctx, services, a: RestockArgs):
    bid = await resolve_branch(ctx, services, a.branch)
    return await services.restocking.recommendations(ctx, bid, a.lookback_days, a.cover_days, None, False, a.limit)


async def _pending(ctx, services, a: PendingPOArgs):
    bid = await resolve_branch(ctx, services, a.branch)
    items, total = await services.purchase_orders.list(ctx, PageParams(1, a.limit), branch_id=bid, open_only=True)
    slim = [{"po_number": p["po_number"], "status": p["status"], "supplier": p["supplier_name"],
             "branch": p["branch_name"], "order_date": p["order_date"], "expected_date": p["expected_date"],
             "total_amount": p["total_amount"], "outstanding_amount_to_pay": p["outstanding_amount"],
             "payment_status": p["payment_status"],
             "lines": [{"medicine": i["medicine_name"], "ordered": i["ordered_quantity"],
                        "received": i["received_quantity"]} for i in p["items"]]} for p in items]
    return {"total_open_orders": total, "orders": slim, "currency": ctx.currency}


async def _branches(ctx, services, a: BranchCompareArgs):
    return await services.analytics.compare_branches(ctx, a.date_from, a.date_to)


async def _knowledge(ctx, services, a: KnowledgeArgs):
    return await services.knowledge.search(ctx, a.query)


@dataclass
class ToolDefinition:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[RequestContext, Any, Any], Awaitable[Any]]


TOOLS: dict[str, ToolDefinition] = {t.name: t for t in [
    ToolDefinition("get_low_stock_medicines",
                   "List medicines whose saleable stock is at or below their minimum threshold, by branch.",
                   LowStockArgs, _low_stock),
    ToolDefinition("get_expiring_medicines",
                   "List batches expiring within N days and already-expired batches, with quantity and cost exposure.",
                   ExpiringArgs, _expiring),
    ToolDefinition("get_inventory_valuation",
                   "Total inventory value at cost and retail, expired stock value, and a per-branch breakdown.",
                   ValuationArgs, _valuation),
    ToolDefinition("analyze_sales_performance",
                   "Net sales, cost, gross profit and margin for a period, top medicines, daily trend; or compare "
                   "this month with the previous month.", SalesArgs, _sales),
    ToolDefinition("get_slow_moving_medicines",
                   "Medicines with stock on hand but no sales for N days, and the cash tied up in them.",
                   SlowMovingArgs, _slow),
    ToolDefinition("generate_restock_recommendation",
                   "Deterministic reorder suggestions (days of stock left, reorder point, quantity, cost, urgency) "
                   "with the full calculation.", RestockArgs, _restock),
    ToolDefinition("get_pending_purchase_orders",
                   "Purchase orders that are submitted or partially received, with outstanding quantities and payments.",
                   PendingPOArgs, _pending),
    ToolDefinition("compare_branch_performance",
                   "Compare branches on revenue, gross profit, inventory value, low stock and stockout risk.",
                   BranchCompareArgs, _branches),
    ToolDefinition("search_knowledge_base",
                   "Search the pharmacy's own uploaded documents (SOPs, supplier policies, procedures). Returns "
                   "passages with source references. Not a source of medical advice.", KnowledgeArgs, _knowledge),
]}


def tool_specs() -> list[ToolSpec]:
    return [ToolSpec(t.name, t.description, t.args_model.model_json_schema()) for t in TOOLS.values()]


async def execute_tool(ctx: RequestContext, services, name: str, raw_args: dict | None) -> tuple[dict, bool]:
    """Validate arguments, run the tool, never raise. Returns (result, is_error)."""
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS)}"}, True
    try:
        args = tool.args_model.model_validate(raw_args or {})
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return {"error": f"Invalid arguments: {problems}"}, True
    try:
        # A SAVEPOINT isolates the tool: if it fails, only its own work is undone and the agent's
        # surrounding transaction (conversation + messages) stays intact.
        async with services.session.begin_nested():
            result = await tool.handler(ctx, services, args)
        return jsonable(result), False
    except AppError as exc:  # business/authorisation errors are safe to show
        return {"error": exc.message}, True
    except Exception:
        logger.exception("Tool %s failed", name)
        return {"error": "The data could not be retrieved due to an internal error."}, True
