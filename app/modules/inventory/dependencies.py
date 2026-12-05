from typing import Annotated

from fastapi import Depends

from app.modules.inventory.services import InventoryService
from app.services_container import ServicesDep


def get_inventory_service(services: ServicesDep) -> InventoryService:
    return services.inventory


InventoryServiceDep = Annotated[InventoryService, Depends(get_inventory_service)]
