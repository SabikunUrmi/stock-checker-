import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import MANAGERS, RequestContext
from app.core.exceptions import NotFoundError
from app.core.pagination import PageParams
from app.modules.inventory.services import InventoryService
from app.modules.notifications.models import Notification
from app.modules.notifications.repositories import NotificationRepository
from app.modules.restocking.services import RestockingService


class NotificationService:
    def __init__(self, session: AsyncSession, repo: NotificationRepository, inventory: InventoryService,
                 restocking: RestockingService):
        self.session, self.repo, self.inventory, self.restocking = session, repo, inventory, restocking

    async def _upsert(self, ctx, key, *, branch_id, type_, severity, title, message, data) -> str:
        existing = await self.repo.find_by_key(ctx.organization_id, key)
        if existing:
            existing.title, existing.message, existing.data, existing.severity = title, message, data, severity
            return "updated"
        self.repo.add(Notification(organization_id=ctx.organization_id, branch_id=branch_id, type=type_,
                                   severity=severity, title=title, message=message, data=data, dedupe_key=key))
        return "created"

    async def refresh(self, ctx: RequestContext) -> dict:
        """Derive today's alerts from live inventory data: one digest per branch and alert type per day."""
        ctx.require_roles(*MANAGERS)
        today = ctx.today()
        result = {"created": 0, "updated": 0}

        def bump(r):
            result[r] += 1

        names = {}
        low = await self.inventory.stock_levels(ctx, low_only=True)
        by_branch: dict = {}
        for l in low:
            names[l["branch_id"]] = l["branch_name"]
            by_branch.setdefault(l["branch_id"], []).append(l)
        for bid, rows in by_branch.items():
            top = [{"medicine": r["medicine_name"], "available": r["saleable_quantity"],
                    "minimum": r["min_stock_threshold"]} for r in rows[:10]]
            bump(await self._upsert(ctx, f"low_stock:{bid}:{today}", branch_id=bid, type_="low_stock",
                                    severity="warning", title=f"{len(rows)} medicines at or below minimum stock",
                                    message=f"{names[bid]}: {', '.join(r['medicine_name'] for r in rows[:5])}"
                                            f"{' and more' if len(rows) > 5 else ''}.", data={"items": top, "count": len(rows)}))

        for status, sev, label in (("expired", "critical", "expired"), ("near_expiry", "warning", "expiring soon")):
            from app.core.pagination import PageParams as PP
            batches, total = await self.inventory.list_batches(ctx, PP(1, 100), status=status)
            grouped: dict = {}
            for b in batches:
                grouped.setdefault(b["branch_id"], []).append(b)
            for bid, rows in grouped.items():
                count = len(rows)
                bump(await self._upsert(
                    ctx, f"{status}:{bid}:{today}", branch_id=bid, type_=status, severity=sev,
                    title=f"{count} batch{'es' if count != 1 else ''} {label}",
                    message=f"{rows[0]['branch_name']}: " + ", ".join(
                        f"{r['medicine_name']} ({r['batch_number']}, {r['expiry_date']})" for r in rows[:4])
                    + (" and more." if count > 4 else "."),
                    data={"items": [{"medicine": r["medicine_name"], "batch": r["batch_number"],
                                     "expiry": r["expiry_date"].isoformat(), "quantity": r["current_quantity"]}
                                    for r in rows[:10]], "count": count}))

        risks = await self.restocking.stockout_risks(ctx)
        rb: dict = {}
        for r in risks:
            rb.setdefault((r["branch_id"], r["branch_name"]), []).append(r)
        for (bid, bname), rows in rb.items():
            crit = sum(1 for r in rows if r["urgency"] == "critical")
            bump(await self._upsert(
                ctx, f"stockout_risk:{bid}:{today}", branch_id=bid, type_="stockout_risk",
                severity="critical" if crit else "warning", title=f"{len(rows)} medicines at risk of stocking out",
                message=f"{bname}: {crit} critical. Review restocking recommendations.",
                data={"items": [{"medicine": r["medicine_name"], "available": r["available_quantity"],
                                 "days_remaining": str(r["days_of_stock_remaining"]) if r["days_of_stock_remaining"] is not None else None,
                                 "urgency": r["urgency"]} for r in rows[:10]], "count": len(rows)}))
        await self.session.commit()
        return result

    async def list(self, ctx: RequestContext, params: PageParams, unread_only: bool = False):
        return await self.repo.list(ctx.organization_id, sorted(ctx.branch_ids), params, unread_only)

    async def unread_count(self, ctx: RequestContext) -> int:
        return await self.repo.unread_count(ctx.organization_id, sorted(ctx.branch_ids))

    async def mark_read(self, ctx: RequestContext, notification_id: uuid.UUID) -> Notification:
        n = await self.repo.get(ctx.organization_id, sorted(ctx.branch_ids), notification_id)
        if n is None:
            raise NotFoundError("Notification not found")
        if not n.is_read:
            n.is_read, n.read_at = True, ctx.now()
            await self.session.commit()
        return n

    async def mark_all_read(self, ctx: RequestContext) -> int:
        n = await self.repo.mark_all_read(ctx.organization_id, sorted(ctx.branch_ids), ctx.now())
        await self.session.commit()
        return n
