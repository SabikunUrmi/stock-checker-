import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str | None = Field(None, max_length=20)
    address: str | None = Field(None, max_length=500)
    phone: str | None = Field(None, max_length=40)


class BranchUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    code: str | None = Field(None, max_length=20)
    address: str | None = Field(None, max_length=500)
    phone: str | None = Field(None, max_length=40)
    is_active: bool | None = None


class BranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    code: str | None
    address: str | None
    phone: str | None
    is_active: bool
    created_at: datetime
