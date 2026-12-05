import uuid

from fastapi import APIRouter, status

from app.modules.ai_agent.dependencies import AgentServiceDep
from app.modules.ai_agent.schemas import ChatRequest, ChatResponse, ConversationDetail, ConversationRead, ToolInfo
from app.modules.ai_agent.tools import TOOLS
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/ai", tags=["ai-assistant"])


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, ctx: ContextDep, service: AgentServiceDep):
    return await service.chat(ctx, body)


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(ctx: ContextDep, service: AgentServiceDep):
    return await service.list_conversations(ctx)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, ctx: ContextDep, service: AgentServiceDep):
    return await service.get_conversation(ctx, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: uuid.UUID, ctx: ContextDep, service: AgentServiceDep):
    await service.delete_conversation(ctx, conversation_id)


@router.get("/tools", response_model=list[ToolInfo])
async def list_tools(ctx: ContextDep):
    return [ToolInfo(name=t.name, description=t.description, parameters=t.args_model.model_json_schema())
            for t in TOOLS.values()]
