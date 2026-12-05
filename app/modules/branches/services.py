import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import OWNER_ONLY, RequestContext
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.audit.services import AuditService
from app.modules.branches.models import Branch
from app.modules.branches.repositories import BranchRepository
from app.modules.branches.schemas import BranchCreate, BranchUpdate


class BranchService:
    def __init__(self, session: AsyncSession, repo: BranchRepository, audit: AuditService):
        self.session, self.repo, self.audit = session, repo, audit

    async def create(self, ctx: RequestContext, data: BranchCreate) -> Branch:
        ctx.require_roles(*OWNER_ONLY)
        if await self.repo.name_exists(ctx.organization_id, data.name):
            raise ConflictError("A branch with this name already exists")
        try:
            branch = await self.repo.add(Branch(organization_id=ctx.organization_id, **data.model_dump()))
            self.audit.record(ctx, "branch.create", "branch", branch.id, data.model_dump())
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise ConflictError("A branch with this name already exists") from None
        return branch

    async def list(self, ctx: RequestContext) -> list[Branch]:
        return await self.repo.list(ctx.organization_id, sorted(ctx.branch_ids))

    async def get(self, ctx: RequestContext, branch_id: uuid.UUID) -> Branch:
        ctx.ensure_branch(branch_id)
        branch = await self.repo.get(ctx.organization_id, branch_id)
        if branch is None:
            raise NotFoundError("Branch not found")
        return branch

    async def update(self, ctx: RequestContext, branch_id: uuid.UUID, data: BranchUpdate) -> Branch:
        ctx.require_roles(*OWNER_ONLY)
        branch = await self.get(ctx, branch_id)
        changes = data.model_dump(exclude_unset=True)
        if "name" in changes and changes["name"] and await self.repo.name_exists(
            ctx.organization_id, changes["name"], exclude=branch.id
        ):
            raise ConflictError("A branch with this name already exists")
        for k, v in changes.items():
            if v is not None or k in ("code", "address", "phone"):
                setattr(branch, k, v)
        self.audit.record(ctx, "branch.update", "branch", branch.id, changes)
        await self.session.commit()
        await self.session.refresh(branch)
        return branch
