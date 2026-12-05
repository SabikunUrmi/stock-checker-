"""MCP server exposing PharmaStock tools, a policies resource and an analysis prompt.
All business logic is reused from the application service layer (via the same tool executor the AI agent uses)."""
from collections.abc import Awaitable, Callable

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from app.core.context import RequestContext
from app.core.exceptions import AppError
from app.db.session import get_sessionmaker
from app.mcp_server.auth import current_user_id
from app.modules.ai_agent.tools import execute_tool, jsonable, resolve_branch
from app.services_container import Services

INSTRUCTIONS = ("PharmaStock AI inventory tools. Every call is scoped to the authenticated user's organization and "
                "branches. Figures come straight from the pharmacy database; nothing is estimated. These tools are "
                "read-only and do not provide medical advice.")


async def _with_context(fn: Callable[[RequestContext, Services], Awaitable[dict]]) -> dict:
    user_id = current_user_id.get()
    if user_id is None:
        raise ToolError("Not authenticated")
    async with get_sessionmaker()() as session:
        services = Services(session)
        try:
            user = await services.users.get_by_id(user_id)
            if user is None or not user.is_active:
                raise ToolError("Not authenticated")
            ctx = await services.organizations.build_context(user)
            return jsonable(await fn(ctx, services))
        except AppError as exc:
            raise ToolError(exc.message) from exc


async def _run_tool(name: str, args: dict) -> dict:
    async def go(ctx, services):
        result, is_error = await execute_tool(ctx, services, name, {k: v for k, v in args.items() if v is not None})
        if is_error:
            raise ToolError(result["error"])
        return result

    return await _with_context(go)


def build_mcp_server() -> FastMCP:
    mcp = FastMCP(
        "PharmaStock AI", instructions=INSTRUCTIONS, stateless_http=True, json_response=True,
        # Authentication is enforced by BearerAuthASGI; Host-header allow-listing would only break real deployments.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    # ------------------------------------------------------------------ tools
    @mcp.tool()
    async def get_inventory_summary(branch: str | None = None) -> dict:
        """Headline inventory picture: stock value (cost/retail), expired value, low-stock count, expiry exposure
        and the number of open purchase orders. Optionally limited to one branch (by name)."""
        async def go(ctx, services):
            bid = await resolve_branch(ctx, services, branch)
            val = await services.inventory.valuation(ctx, bid)
            low = await services.inventory.stock_levels(ctx, bid, low_only=True)
            exp = await services.expiry.dashboard(ctx, bid)
            n_open, open_value = await services.purchase_orders.repo.open_totals(
                ctx.organization_id, ctx.resolve_branches(bid))
            return {"currency": ctx.currency, "as_of": ctx.today(), "inventory_value": val, "low_stock_count": len(low),
                    "expiry": {k: exp[k] for k in ("warning_days", "expired_batches", "expired_cost_exposure",
                                                    "near_expiry_batches", "near_expiry_cost_exposure")},
                    "open_purchase_orders": {"count": n_open, "total_value": open_value}}
        return await _with_context(go)

    @mcp.tool()
    async def get_expiring_batches(days: int = 30, include_expired: bool = True, branch: str | None = None,
                                   limit: int = 15) -> dict:
        """Batches expiring within `days` days (and optionally already-expired ones) with quantity and cost exposure."""
        return await _run_tool("get_expiring_medicines", {"days": days, "include_expired": include_expired,
                                                          "branch": branch, "limit": limit})

    @mcp.tool()
    async def get_low_stock_medicines(branch: str | None = None, limit: int = 20) -> dict:
        """Medicines whose saleable (non-expired) stock is at or below their minimum threshold."""
        return await _run_tool("get_low_stock_medicines", {"branch": branch, "limit": limit})

    @mcp.tool()
    async def get_sales_summary(date_from: str | None = None, date_to: str | None = None, branch: str | None = None,
                                sort_by: str = "revenue", limit: int = 10) -> dict:
        """Net sales, gross profit, margin and top medicines for a period (dates as YYYY-MM-DD; default last 30 days).
        sort_by: revenue | gross_profit | margin_pct | units."""
        return await _run_tool("analyze_sales_performance", {"date_from": date_from, "date_to": date_to,
                                                             "branch": branch, "sort_by": sort_by, "limit": limit})

    @mcp.tool()
    async def get_restock_recommendations(branch: str | None = None, cover_days: int | None = None,
                                          limit: int = 8) -> dict:
        """Deterministic reorder suggestions with the full calculation for each medicine."""
        return await _run_tool("generate_restock_recommendation", {"branch": branch, "cover_days": cover_days,
                                                                   "limit": limit})

    # ------------------------------------------------------------------ resource
    @mcp.resource("pharmacy://inventory/policies", mime_type="text/markdown")
    async def inventory_policies() -> str:
        """The inventory rules this system enforces, with this organization's configured thresholds."""
        async def go(ctx, services):
            org = await services.organizations.get_current(ctx)
            return {"text": POLICIES.format(
                org=org.name, warn=org.expiry_warning_days, slow=org.slow_moving_days, safety=org.safety_stock_days,
                lead=org.default_lead_time_days, cover=org.restock_cover_days, lookback=org.restock_lookback_days,
                currency=org.currency)}
        return (await _with_context(go))["text"]

    # ------------------------------------------------------------------ prompt
    @mcp.prompt()
    def inventory_analysis(focus: str = "overall", branch: str | None = None) -> str:
        """Guide an assistant through a grounded inventory review. focus: overall | expiry | stockouts | cash."""
        scope = f"for the branch '{branch}'" if branch else "across all accessible branches"
        steps = {
            "overall": "1. get_inventory_summary\n2. get_low_stock_medicines\n3. get_expiring_batches (days=30)\n4. get_sales_summary\n5. get_restock_recommendations",
            "expiry": "1. get_expiring_batches (days=30, then days=90)\n2. get_inventory_summary for exposure totals",
            "stockouts": "1. get_low_stock_medicines\n2. get_restock_recommendations (cover_days=7)\n3. get_sales_summary (sort_by=units)",
            "cash": "1. get_inventory_summary\n2. get_expiring_batches (include_expired=true)\n3. get_sales_summary (sort_by=gross_profit)",
        }.get(focus, "1. get_inventory_summary")
        return (f"You are reviewing pharmacy inventory {scope}. Focus: {focus}.\n\nCall these tools in order and base every "
                f"statement on their results:\n{steps}\n\nThen write: (a) three headline findings with exact figures and the "
                "currency, (b) the actions you recommend, ranked by financial impact, (c) any data that was unavailable. "
                "Do not estimate missing numbers. Do not give medical advice. Read pharmacy://inventory/policies for the rules.")

    # The session manager is created lazily by streamable_http_app(); make it available for mounting.
    mcp.streamable_http_app()
    return mcp


POLICIES = """# {org}: inventory policies enforced by PharmaStock AI

## Stock tracking
- Stock is tracked per **branch and batch**; the medicine catalog holds no quantities.
- Every quantity change creates an immutable ledger entry (receive, sale, return, adjustment, transfer, expiry removal, supplier return).
- Stock can never go negative; adjustments require a reason.

## Expiry
- Items are **near expiry** when they expire within **{warn} days**. Expired stock is never saleable and is excluded from available stock.
- Expired stock is never deleted automatically: removal is an explicit, audited action; supplier returns need a supplier on the batch.
- Sales and recommendations follow **FEFO**: the batch with the earliest unexpired date is used first.

## Purchasing
- Purchase orders move Draft -> Submitted -> Partially Received -> Received (or Cancelled before any receipt).
- Receiving updates batches, the ledger and the order atomically.

## Restocking rules ({currency})
- Demand is the simple average daily sales over the last **{lookback} days** (no seasonal forecasting).
- Safety stock = **{safety} days** of demand; reorder point = demand during supplier lead time (default **{lead} days**) + safety stock, never below the medicine's minimum.
- Orders target **{cover} days** of cover above the reorder point; stock already on open purchase orders is counted.
- Medicines with no sale in **{slow} days** (and stock older than that) are reported as slow-moving.

## Scope
- These tools report on inventory and operations only. They do not provide medical advice.
"""
