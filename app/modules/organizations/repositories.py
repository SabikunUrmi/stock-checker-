import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.branches.models import BranchMember
from app.modules.organizations.models import Organization, OrganizationMember


class OrganizationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_org(self, org: Organization) -> Organization:
        self.session.add(org)
        await self.session.flush()
        return org

    async def get_org(self, org_id: uuid.UUID) -> Organization | None:
        return await self.session.get(Organization, org_id)

    async def add_member(self, member: OrganizationMember) -> OrganizationMember:
        self.session.add(member)
        await self.session.flush()
        return member

    async def get_member_by_user(self, user_id: uuid.UUID) -> OrganizationMember | None:
        res = await self.session.execute(select(OrganizationMember).where(OrganizationMember.user_id == user_id))
        return res.scalar_one_or_none()

    async def get_member(self, org_id: uuid.UUID, member_id: uuid.UUID) -> OrganizationMember | None:
        res = await self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.id == member_id, OrganizationMember.organization_id == org_id
            )
        )
        return res.scalar_one_or_none()

    async def member_branch_ids(self, member_id: uuid.UUID) -> set[uuid.UUID]:
        res = await self.session.execute(select(BranchMember.branch_id).where(BranchMember.member_id == member_id))
        return set(res.scalars())

    async def set_member_branches(self, member_id: uuid.UUID, branch_ids: set[uuid.UUID]) -> None:
        await self.session.execute(delete(BranchMember).where(BranchMember.member_id == member_id))
        for bid in branch_ids:
            self.session.add(BranchMember(member_id=member_id, branch_id=bid))
        await self.session.flush()

    async def list_members(self, org_id: uuid.UUID):
        res = await self.session.execute(
            select(OrganizationMember, User)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id)
            .order_by(User.full_name)
        )
        rows = res.all()
        links = await self.session.execute(
            select(BranchMember.member_id, BranchMember.branch_id).where(
                BranchMember.member_id.in_([m.id for m, _ in rows] or [uuid.uuid4()])
            )
        )
        by_member: dict[uuid.UUID, list[uuid.UUID]] = {}
        for mid, bid in links:
            by_member.setdefault(mid, []).append(bid)
        return rows, by_member
