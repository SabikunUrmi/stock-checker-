from typing import Annotated

from fastapi import Depends

from app.modules.ai_agent.services import AgentService
from app.services_container import ServicesDep


def get_agent_service(services: ServicesDep) -> AgentService:
    return services.agent


AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
