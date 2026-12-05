from typing import Annotated

from fastapi import Depends

from app.modules.analytics.services import AnalyticsService
from app.services_container import ServicesDep


def get_analytics_service(services: ServicesDep) -> AnalyticsService:
    return services.analytics


AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
