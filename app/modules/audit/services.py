from datetime import date, datetime
from decimal import Decimal

from app.core.context import OWNER_ONLY, RequestContext
from app.core.pagination import PageParams
from app.modules.audit.models import AuditLog
from app.modules.audit.repositories import AuditRepository


def _clean(value):
    """Make audit details JSON-safe."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_clean(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


class AuditService:
    def __init__(self, repo: AuditRepository):
        self.repo = repo

    def record(self, ctx: RequestContext, action: str, entity_type: str, entity_id=None, details: dict | None = None):
        """Adds an audit row to the caller's open transaction (committed with the business change)."""
        self.repo.add(
            AuditLog(
                organization_id=ctx.organization_id,
                user_id=ctx.user_id,
                action=action,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id else None,
                details=_clean(details) if details else None,
            )
        )

    async def list(self, ctx: RequestContext, params: PageParams, action=None, entity_type=None):
        ctx.require_roles(*OWNER_ONLY)
        return await self.repo.list(ctx.organization_id, params, action, entity_type)
