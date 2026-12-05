import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Organization(IdMixin, TimestampMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("expiry_warning_days > 0", name="expiry_warning_positive"),
        CheckConstraint("slow_moving_days > 0", name="slow_moving_positive"),
        CheckConstraint("safety_stock_days >= 0", name="safety_days_nonneg"),
        CheckConstraint("default_lead_time_days >= 0", name="lead_time_nonneg"),
        CheckConstraint("restock_cover_days > 0", name="cover_days_positive"),
        CheckConstraint("restock_lookback_days > 0", name="lookback_positive"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="BDT")
    country: Mapped[str] = mapped_column(String(2), nullable=False, server_default="BD")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Dhaka")
    expiry_warning_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("90"))
    slow_moving_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    safety_stock_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    default_lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("7"))
    restock_cover_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("14"))
    restock_lookback_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("30"))


class OrganizationMember(IdMixin, TimestampMixin, Base):
    __tablename__ = "organization_members"
    __table_args__ = (
        # MVP: a user belongs to exactly one organization.
        CheckConstraint("role in ('owner','manager','staff')", name="role_valid"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
