import uuid

from fastapi import APIRouter

from app.core.pagination import Page, PageDep
from app.modules.notifications.dependencies import NotificationServiceDep
from app.modules.notifications.schemas import NotificationRead, RefreshResult, UnreadCount
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationRead])
async def list_notifications(ctx: ContextDep, service: NotificationServiceDep, params: PageDep,
                             unread_only: bool = False):
    items, total = await service.list(ctx, params, unread_only)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(ctx: ContextDep, service: NotificationServiceDep):
    return {"unread": await service.unread_count(ctx)}


@router.post("/refresh", response_model=RefreshResult)
async def refresh(ctx: ContextDep, service: NotificationServiceDep):
    return await service.refresh(ctx)


@router.post("/read-all", response_model=UnreadCount)
async def read_all(ctx: ContextDep, service: NotificationServiceDep):
    await service.mark_all_read(ctx)
    return {"unread": 0}


@router.post("/{notification_id}/read", response_model=NotificationRead)
async def mark_read(notification_id: uuid.UUID, ctx: ContextDep, service: NotificationServiceDep):
    return await service.mark_read(ctx, notification_id)
