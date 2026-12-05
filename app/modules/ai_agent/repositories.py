
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai_agent.models import Conversation, Message


class ConversationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_conversation(self, c: Conversation) -> Conversation:
        self.session.add(c)
        await self.session.flush()
        return c

    async def get(self, org_id, user_id, conversation_id) -> Conversation | None:
        res = await self.session.execute(select(Conversation).where(
            Conversation.id == conversation_id, Conversation.organization_id == org_id,
            Conversation.user_id == user_id))
        return res.scalar_one_or_none()

    async def list_for_user(self, org_id, user_id, limit: int = 50):
        res = await self.session.execute(select(Conversation).where(
            Conversation.organization_id == org_id, Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc()).limit(limit))
        return list(res.scalars())

    async def delete(self, conv: Conversation) -> None:
        await self.session.delete(conv)
        await self.session.flush()

    async def add_message(self, m: Message) -> Message:
        self.session.add(m)
        await self.session.flush()
        return m

    async def messages(self, conversation_id) -> list[Message]:
        res = await self.session.execute(select(Message).where(Message.conversation_id == conversation_id)
                                         .order_by(Message.created_at, Message.id))
        return list(res.scalars())

    async def recent_text_messages(self, conversation_id, limit: int = 20) -> list[Message]:
        """Replayable history: user questions and final assistant answers (tool plumbing is not replayed)."""
        res = await self.session.execute(
            select(Message).where(Message.conversation_id == conversation_id, Message.role.in_(("user", "assistant")),
                                  Message.content.is_not(None))
            .order_by(Message.created_at.desc(), Message.id).limit(limit))
        return list(reversed(list(res.scalars())))
