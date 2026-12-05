import uuid

from fastapi import APIRouter, status

from app.modules.auth.dependencies import CurrentUser
from app.modules.organizations.dependencies import ContextDep, OrganizationServiceDep
from app.modules.organizations.schemas import (
    CurrentOrganization, MemberCreate, MemberRead, MemberUpdate, OrganizationCreate, OrganizationRead,
    OrganizationUpdate,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_organization(body: OrganizationCreate, user: CurrentUser, service: OrganizationServiceDep):
    org, _ = await service.create_organization(user, body)
    return org


@router.get("/current", response_model=CurrentOrganization)
async def current_organization(ctx: ContextDep, service: OrganizationServiceDep):
    org = await service.get_current(ctx)
    data = OrganizationRead.model_validate(org).model_dump()
    return CurrentOrganization(**data, role=ctx.role, branch_ids=sorted(ctx.branch_ids))


@router.patch("/current", response_model=OrganizationRead)
async def update_current_organization(body: OrganizationUpdate, ctx: ContextDep, service: OrganizationServiceDep):
    return await service.update_settings(ctx, body)


@router.get("/members", response_model=list[MemberRead])
async def list_members(ctx: ContextDep, service: OrganizationServiceDep):
    return await service.list_members(ctx)


@router.post("/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
async def create_member(body: MemberCreate, ctx: ContextDep, service: OrganizationServiceDep):
    return await service.create_member(ctx, body)


@router.patch("/members/{member_id}", response_model=MemberRead)
async def update_member(member_id: uuid.UUID, body: MemberUpdate, ctx: ContextDep, service: OrganizationServiceDep):
    return await service.update_member(ctx, member_id, body)
