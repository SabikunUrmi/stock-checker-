from typing import Annotated

from fastapi import Depends

from app.services_container import ServicesDep
from app.modules.audit.services import AuditService


def get_audit_service(services: ServicesDep) -> AuditService:
    return services.audit


AuditServiceDep = Annotated[AuditService, Depends(get_audit_service)]
