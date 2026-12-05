from typing import Annotated

from fastapi import Depends

from app.modules.purchase_orders.services import PurchaseOrderService
from app.services_container import ServicesDep


def get_purchase_order_service(services: ServicesDep) -> PurchaseOrderService:
    return services.purchase_orders


PurchaseOrderServiceDep = Annotated[PurchaseOrderService, Depends(get_purchase_order_service)]
