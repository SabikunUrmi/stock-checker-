from typing import Annotated

from fastapi import Depends

from app.modules.branches.services import BranchService
from app.services_container import ServicesDep


def get_branch_service(services: ServicesDep) -> BranchService:
    return services.branches


BranchServiceDep = Annotated[BranchService, Depends(get_branch_service)]
