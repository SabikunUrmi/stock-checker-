import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None


class ToolUse(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    is_error: bool = False


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    role: str
    content: str | None
    tool_calls: list | None
    tool_name: str | None
    tool_result: dict | None
    sources: list | None
    created_at: datetime


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    title: str
    answer: MessageRead
    tools_used: list[ToolUse]
    sources: list[dict[str, Any]]


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationRead):
    messages: list[MessageRead]


class ToolInfo(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
