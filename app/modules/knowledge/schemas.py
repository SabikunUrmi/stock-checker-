import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    filename: str
    content_type: str
    size_bytes: int
    status: str
    chunk_count: int
    created_at: datetime


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    limit: int = Field(5, ge=1, le=10)


class Passage(BaseModel):
    source_index: int
    document_id: uuid.UUID
    title: str
    filename: str
    chunk_index: int
    page: int | None
    similarity: Decimal
    text: str


class SearchResponse(BaseModel):
    query: str
    found: bool
    passages: list[Passage]
    note: str


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class AskResponse(BaseModel):
    answer: str
    found: bool
    refused: bool = False
    sources: list[dict[str, Any]]
    disclaimer: str = "Answers come from your uploaded documents and are not medical advice."
