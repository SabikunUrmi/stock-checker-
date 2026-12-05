from typing import Annotated

from fastapi import Depends

from app.modules.notifications.services import NotificationService
from app.services_container import ServicesDep


def get_notification_service(services: ServicesDep) -> NotificationService:
    return services.notifications


NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
