import uuid

from fastapi import APIRouter, status

from app.modules.branches.dependencies import BranchServiceDep
from app.modules.branches.schemas import BranchCreate, BranchRead, BranchUpdate
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/branches", tags=["branches"])


@router.post("", response_model=BranchRead, status_code=status.HTTP_201_CREATED)
async def create_branch(body: BranchCreate, ctx: ContextDep, service: BranchServiceDep):
    return await service.create(ctx, body)


@router.get("", response_model=list[BranchRead])
async def list_branches(ctx: ContextDep, service: BranchServiceDep):
    return await service.list(ctx)


@router.get("/{branch_id}", response_model=BranchRead)
async def get_branch(branch_id: uuid.UUID, ctx: ContextDep, service: BranchServiceDep):
    return await service.get(ctx, branch_id)


@router.patch("/{branch_id}", response_model=BranchRead)
async def update_branch(branch_id: uuid.UUID, body: BranchUpdate, ctx: ContextDep, service: BranchServiceDep):
    return await service.update(ctx, branch_id, body)
