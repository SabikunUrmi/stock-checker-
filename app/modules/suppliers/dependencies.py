from typing import Annotated

from fastapi import Depends

from app.modules.suppliers.services import SupplierService
from app.services_container import ServicesDep


def get_supplier_service(services: ServicesDep) -> SupplierService:
    return services.suppliers


SupplierServiceDep = Annotated[SupplierService, Depends(get_supplier_service)]
