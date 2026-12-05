
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, paginate
from app.modules.knowledge.models import KnowledgeChunk, KnowledgeDocument


class KnowledgeRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_document(self, doc: KnowledgeDocument) -> KnowledgeDocument:
        self.session.add(doc)
        await self.session.flush()
        return doc

    def add_chunks(self, chunks: list[KnowledgeChunk]) -> None:
        self.session.add_all(chunks)

    async def get_document(self, org_id, doc_id) -> KnowledgeDocument | None:
        res = await self.session.execute(select(KnowledgeDocument).where(
            KnowledgeDocument.id == doc_id, KnowledgeDocument.organization_id == org_id))
        return res.scalar_one_or_none()

    async def list_documents(self, org_id, params: PageParams):
        stmt = select(KnowledgeDocument).where(KnowledgeDocument.organization_id == org_id).order_by(
            KnowledgeDocument.created_at.desc())
        rows, total = await paginate(self.session, stmt, params)
        return [r[0] for r in rows], total

    async def delete_document(self, doc) -> None:
        await self.session.delete(doc)
        await self.session.flush()

    async def nearest(self, org_id, query_vector: list[float], limit: int):
        """Exact cosine-similarity search, ALWAYS restricted to the caller's organization."""
        distance = KnowledgeChunk.embedding.cosine_distance(query_vector)
        stmt = (select(KnowledgeChunk, KnowledgeDocument, (1 - distance).label("similarity"))
                .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                .where(KnowledgeChunk.organization_id == org_id, KnowledgeDocument.organization_id == org_id,
                       KnowledgeDocument.status == "ready")
                .order_by(distance, KnowledgeChunk.id).limit(limit))
        return (await self.session.execute(stmt)).all()
