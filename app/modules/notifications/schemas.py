import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    branch_id: uuid.UUID | None
    type: str
    severity: str
    title: str
    message: str
    data: dict | None
    is_read: bool
    created_at: datetime


class UnreadCount(BaseModel):
    unread: int


class RefreshResult(BaseModel):
    created: int
    updated: int
