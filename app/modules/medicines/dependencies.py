from typing import Annotated

from fastapi import Depends

from app.modules.medicines.services import MedicineService
from app.services_container import ServicesDep


def get_medicine_service(services: ServicesDep) -> MedicineService:
    return services.medicines


MedicineServiceDep = Annotated[MedicineService, Depends(get_medicine_service)]
