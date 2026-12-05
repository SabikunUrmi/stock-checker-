import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.audit.models import AuditLog


class AuditRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, log: AuditLog) -> None:
        self.session.add(log)

    async def list(self, organization_id: uuid.UUID, params: PageParams, action: str | None, entity_type: str | None):
        stmt = select(AuditLog).where(AuditLog.organization_id == organization_id)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        rows, total = await paginate(self.session, stmt.order_by(AuditLog.created_at.desc()), params)
        return [r[0] for r in rows], total
