import uuid

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.notifications.models import Notification


class NotificationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _visible(self, org_id, branch_ids):
        return (Notification.organization_id == org_id,
                or_(Notification.branch_id.is_(None), Notification.branch_id.in_(branch_ids or [uuid.uuid4()])))

    async def find_by_key(self, org_id, key) -> Notification | None:
        res = await self.session.execute(select(Notification).where(
            Notification.organization_id == org_id, Notification.dedupe_key == key))
        return res.scalar_one_or_none()

    def add(self, n: Notification) -> None:
        self.session.add(n)

    async def list(self, org_id, branch_ids, params: PageParams, unread_only: bool):
        stmt = select(Notification).where(*self._visible(org_id, branch_ids))
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        rows, total = await paginate(self.session, stmt.order_by(Notification.created_at.desc(), Notification.id), params)
        return [r[0] for r in rows], total

    async def unread_count(self, org_id, branch_ids) -> int:
        return (await self.session.execute(select(func.count(Notification.id)).where(
            *self._visible(org_id, branch_ids), Notification.is_read.is_(False)))).scalar_one()

    async def get(self, org_id, branch_ids, notification_id) -> Notification | None:
        res = await self.session.execute(select(Notification).where(
            Notification.id == notification_id, *self._visible(org_id, branch_ids)))
        return res.scalar_one_or_none()

    async def mark_all_read(self, org_id, branch_ids, now) -> int:
        res = await self.session.execute(update(Notification).where(
            *self._visible(org_id, branch_ids), Notification.is_read.is_(False)).values(is_read=True, read_at=now))
        return res.rowcount or 0
