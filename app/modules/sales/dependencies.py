from typing import Annotated

from fastapi import Depends

from app.modules.sales.services import SalesService
from app.services_container import ServicesDep


def get_sales_service(services: ServicesDep) -> SalesService:
    return services.sales


SalesServiceDep = Annotated[SalesService, Depends(get_sales_service)]
