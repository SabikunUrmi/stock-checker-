import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.branches.models import Branch


class BranchRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, branch: Branch) -> Branch:
        self.session.add(branch)
        await self.session.flush()
        return branch

    async def get(self, org_id: uuid.UUID, branch_id: uuid.UUID) -> Branch | None:
        res = await self.session.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == org_id)
        )
        return res.scalar_one_or_none()

    async def org_branch_ids(self, org_id: uuid.UUID) -> set[uuid.UUID]:
        res = await self.session.execute(select(Branch.id).where(Branch.organization_id == org_id))
        return set(res.scalars())

    async def list(self, org_id: uuid.UUID, branch_ids: list[uuid.UUID]) -> list[Branch]:
        res = await self.session.execute(
            select(Branch)
            .where(Branch.organization_id == org_id, Branch.id.in_(branch_ids))
            .order_by(Branch.name)
        )
        return list(res.scalars())

    async def name_exists(self, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> bool:
        stmt = select(Branch.id).where(Branch.organization_id == org_id, Branch.name.ilike(name))
        if exclude:
            stmt = stmt.where(Branch.id != exclude)
        return (await self.session.execute(stmt)).first() is not None
