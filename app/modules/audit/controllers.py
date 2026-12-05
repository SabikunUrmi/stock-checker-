from fastapi import APIRouter

from app.core.pagination import Page, PageDep
from app.modules.audit.dependencies import AuditServiceDep
from app.modules.audit.schemas import AuditLogRead
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=Page[AuditLogRead])
async def list_audit_logs(ctx: ContextDep, service: AuditServiceDep, params: PageDep,
                          action: str | None = None, entity_type: str | None = None):
    items, total = await service.list(ctx, params, action, entity_type)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)
