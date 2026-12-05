import uuid

from fastapi import APIRouter, File, Form, UploadFile, status

from app.core.pagination import Page, PageDep
from app.modules.knowledge.dependencies import KnowledgeServiceDep
from app.modules.knowledge.processing import MAX_BYTES
from app.modules.knowledge.schemas import AskRequest, AskResponse, DocumentRead, SearchRequest, SearchResponse
from app.modules.organizations.dependencies import ContextDep

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(ctx: ContextDep, service: KnowledgeServiceDep, file: UploadFile = File(...),
                          title: str | None = Form(None)):
    data = await file.read(MAX_BYTES + 1)  # never buffer more than the limit
    return await service.upload(ctx, file.filename or "", file.content_type, data, title)


@router.get("/documents", response_model=Page[DocumentRead])
async def list_documents(ctx: ContextDep, service: KnowledgeServiceDep, params: PageDep):
    items, total = await service.list_documents(ctx, params)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/documents/{doc_id}", response_model=DocumentRead)
async def get_document(doc_id: uuid.UUID, ctx: ContextDep, service: KnowledgeServiceDep):
    return await service.get_document(ctx, doc_id)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(doc_id: uuid.UUID, ctx: ContextDep, service: KnowledgeServiceDep):
    await service.delete_document(ctx, doc_id)


@router.post("/search", response_model=SearchResponse)
async def search(body: SearchRequest, ctx: ContextDep, service: KnowledgeServiceDep):
    return await service.search(ctx, body.query, body.limit)


@router.post("/ask", response_model=AskResponse)
async def ask(body: AskRequest, ctx: ContextDep, service: KnowledgeServiceDep):
    return await service.ask(ctx, body.question)
