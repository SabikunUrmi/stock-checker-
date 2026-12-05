from typing import Annotated

from fastapi import Depends

from app.modules.restocking.services import RestockingService
from app.services_container import ServicesDep


def get_restocking_service(services: ServicesDep) -> RestockingService:
    return services.restocking


RestockingServiceDep = Annotated[RestockingService, Depends(get_restocking_service)]
