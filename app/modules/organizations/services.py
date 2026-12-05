import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import OWNER_ONLY, RequestContext, Role
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import hash_password
from app.modules.audit.services import AuditService
from app.modules.auth.models import User
from app.modules.auth.repositories import UserRepository
from app.modules.branches.repositories import BranchRepository
from app.modules.organizations.models import Organization, OrganizationMember
from app.modules.organizations.repositories import OrganizationRepository
from app.modules.organizations.schemas import MemberCreate, MemberUpdate, OrganizationCreate, OrganizationUpdate


class OrganizationService:
    def __init__(self, session: AsyncSession, repo: OrganizationRepository, branches: BranchRepository,
                 users: UserRepository, audit: AuditService):
        self.session, self.repo, self.branches, self.users, self.audit = session, repo, branches, users, audit

    async def build_context(self, user: User) -> RequestContext:
        member = await self.repo.get_member_by_user(user.id)
        if not member or not member.is_active:
            raise PermissionDeniedError("Join or create an organization first")
        org = await self.repo.get_org(member.organization_id)
        org_branches = frozenset(await self.branches.org_branch_ids(org.id))
        if member.role == Role.OWNER:
            allowed = org_branches
        else:
            allowed = frozenset(await self.repo.member_branch_ids(member.id)) & org_branches
        return RequestContext(
            user_id=user.id, member_id=member.id, organization_id=org.id, role=Role(member.role),
            timezone=org.timezone, org_branch_ids=org_branches, branch_ids=allowed, full_name=user.full_name,
            currency=org.currency, expiry_warning_days=org.expiry_warning_days,
            slow_moving_days=org.slow_moving_days, safety_stock_days=org.safety_stock_days,
            default_lead_time_days=org.default_lead_time_days, restock_cover_days=org.restock_cover_days,
            restock_lookback_days=org.restock_lookback_days,
        )

    async def create_organization(self, user: User, data: OrganizationCreate) -> tuple[Organization, OrganizationMember]:
        if await self.repo.get_member_by_user(user.id):
            raise ConflictError("You already belong to an organization")
        try:
            org = await self.repo.add_org(Organization(**data.model_dump()))
            member = await self.repo.add_member(
                OrganizationMember(organization_id=org.id, user_id=user.id, role=Role.OWNER.value)
            )
            self.audit.record(
                RequestContext(user.id, member.id, org.id, Role.OWNER, org.timezone, frozenset(), frozenset()),
                "organization.create", "organization", org.id, {"name": org.name},
            )
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("You already belong to an organization") from None
        return org, member

    async def get_current(self, ctx: RequestContext) -> Organization:
        org = await self.repo.get_org(ctx.organization_id)
        if org is None:
            raise NotFoundError("Organization not found")
        return org

    async def update_settings(self, ctx: RequestContext, data: OrganizationUpdate) -> Organization:
        ctx.require_roles(*OWNER_ONLY)
        org = await self.get_current(ctx)
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        for k, v in changes.items():
            setattr(org, k, v)
        self.audit.record(ctx, "organization.update", "organization", org.id, changes)
        await self.session.commit()
        await self.session.refresh(org)
        return org

    # ---- members (controlled staff creation + role/branch assignment) ----
    async def _validate_branches(self, ctx: RequestContext, branch_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        ids = set(branch_ids)
        if not ids <= ctx.org_branch_ids:
            raise BusinessRuleError("One or more branches do not belong to your organization")
        return ids

    async def list_members(self, ctx: RequestContext):
        ctx.require_roles(*OWNER_ONLY)
        rows, links = await self.repo.list_members(ctx.organization_id)
        return [
            {"member_id": m.id, "user_id": u.id, "email": u.email, "full_name": u.full_name, "role": m.role,
             "is_active": m.is_active, "branch_ids": links.get(m.id, [])}
            for m, u in rows
        ]

    async def create_member(self, ctx: RequestContext, data: MemberCreate) -> dict:
        ctx.require_roles(*OWNER_ONLY)
        branch_ids = await self._validate_branches(ctx, data.branch_ids)
        if await self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists")
        try:
            user = await self.users.add(User(email=data.email, full_name=data.full_name,
                                             password_hash=hash_password(data.password)))
            member = await self.repo.add_member(
                OrganizationMember(organization_id=ctx.organization_id, user_id=user.id, role=data.role.value)
            )
            await self.repo.set_member_branches(member.id, branch_ids)
            self.audit.record(ctx, "member.create", "member", member.id,
                              {"email": user.email, "role": data.role, "branch_ids": branch_ids})
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("An account with this email already exists") from None
        return {"member_id": member.id, "user_id": user.id, "email": user.email, "full_name": user.full_name,
                "role": member.role, "is_active": member.is_active, "branch_ids": sorted(branch_ids)}

    async def update_member(self, ctx: RequestContext, member_id: uuid.UUID, data: MemberUpdate) -> dict:
        ctx.require_roles(*OWNER_ONLY)
        member = await self.repo.get_member(ctx.organization_id, member_id)
        if member is None:
            raise NotFoundError("Member not found")
        if member.role == Role.OWNER:
            raise BusinessRuleError("The owner's membership cannot be modified")
        changes = {}
        if data.role is not None:
            member.role = data.role.value
            changes["role"] = data.role
        if data.is_active is not None:
            member.is_active = data.is_active
            changes["is_active"] = data.is_active
        if data.branch_ids is not None:
            ids = await self._validate_branches(ctx, data.branch_ids)
            await self.repo.set_member_branches(member.id, ids)
            changes["branch_ids"] = ids
        self.audit.record(ctx, "member.update", "member", member.id, changes)
        await self.session.commit()
        user = await self.users.get_by_id(member.user_id)
        branch_ids = await self.repo.member_branch_ids(member.id)
        return {"member_id": member.id, "user_id": user.id, "email": user.email, "full_name": user.full_name,
                "role": member.role, "is_active": member.is_active, "branch_ids": sorted(branch_ids)}
