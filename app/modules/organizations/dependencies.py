from typing import Annotated

from fastapi import Depends

from app.core.context import RequestContext
from app.modules.auth.dependencies import CurrentUser
from app.modules.organizations.services import OrganizationService
from app.services_container import ServicesDep


def get_organization_service(services: ServicesDep) -> OrganizationService:
    return services.organizations


OrganizationServiceDep = Annotated[OrganizationService, Depends(get_organization_service)]


async def get_request_context(user: CurrentUser, service: OrganizationServiceDep) -> RequestContext:
    return await service.build_context(user)


ContextDep = Annotated[RequestContext, Depends(get_request_context)]
