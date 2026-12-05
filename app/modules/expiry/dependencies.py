from typing import Annotated

from fastapi import Depends

from app.modules.expiry.services import ExpiryService
from app.services_container import ServicesDep


def get_expiry_service(services: ServicesDep) -> ExpiryService:
    return services.expiry


ExpiryServiceDep = Annotated[ExpiryService, Depends(get_expiry_service)]
