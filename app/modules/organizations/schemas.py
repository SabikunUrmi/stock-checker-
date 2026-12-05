import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.context import Role
from app.modules.auth.schemas import RegisterRequest


def _check_tz(v: str | None) -> str | None:
    if v is not None:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown timezone") from None
    return v


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    currency: str = Field("BDT", min_length=3, max_length=3)
    country: str = Field("BD", min_length=2, max_length=2)
    timezone: str = "Asia/Dhaka"

    _tz = field_validator("timezone")(_check_tz)

    @field_validator("currency", "country")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class OrganizationUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)
    timezone: str | None = None
    expiry_warning_days: int | None = Field(None, ge=1, le=730)
    slow_moving_days: int | None = Field(None, ge=1, le=730)
    safety_stock_days: int | None = Field(None, ge=0, le=90)
    default_lead_time_days: int | None = Field(None, ge=0, le=180)
    restock_cover_days: int | None = Field(None, ge=1, le=180)
    restock_lookback_days: int | None = Field(None, ge=7, le=365)

    _tz = field_validator("timezone")(_check_tz)


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    currency: str
    country: str
    timezone: str
    expiry_warning_days: int
    slow_moving_days: int
    safety_stock_days: int
    default_lead_time_days: int
    restock_cover_days: int
    restock_lookback_days: int


class CurrentOrganization(OrganizationRead):
    role: Role
    branch_ids: list[uuid.UUID]


class MemberCreate(RegisterRequest):
    role: Role
    branch_ids: list[uuid.UUID] = []

    @field_validator("role")
    @classmethod
    def _not_owner(cls, v: Role) -> Role:
        if v == Role.OWNER:
            raise ValueError("role must be manager or staff")
        return v


class MemberUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None
    branch_ids: list[uuid.UUID] | None = None

    @field_validator("role")
    @classmethod
    def _not_owner(cls, v):
        if v == Role.OWNER:
            raise ValueError("role must be manager or staff")
        return v


class MemberRead(BaseModel):
    member_id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    branch_ids: list[uuid.UUID]
