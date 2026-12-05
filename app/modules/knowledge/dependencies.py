from typing import Annotated

from fastapi import Depends

from app.modules.knowledge.services import KnowledgeService
from app.services_container import ServicesDep


def get_knowledge_service(services: ServicesDep) -> KnowledgeService:
    return services.knowledge


KnowledgeServiceDep = Annotated[KnowledgeService, Depends(get_knowledge_service)]
