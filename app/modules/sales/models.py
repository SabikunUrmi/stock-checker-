import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Sale(IdMixin, TimestampMixin, Base):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("organization_id", "sale_number", name="uq_sales_org_number"),
        CheckConstraint("status in ('completed','partially_returned','returned','cancelled')", name="status_valid"),
        CheckConstraint("payment_method in ('cash','card','mobile_banking','other')", name="payment_method_valid"),
        CheckConstraint("subtotal >= 0 AND discount_amount >= 0 AND discount_amount <= subtotal", name="discount_valid"),
        CheckConstraint("total_amount = subtotal - discount_amount", name="total_consistent"),
        CheckConstraint("refunded_amount >= 0 AND refunded_amount <= total_amount", name="refund_valid"),
        Index("ix_sales_org_branch_sold", "organization_id", "branch_id", "sold_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    sale_number: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="completed")
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    subtotal: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    discount_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    refunded_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sold_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SaleItem(IdMixin, Base):
    """One row per batch drawn from (a line may span several batches under FEFO)."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("returned_quantity >= 0 AND returned_quantity <= quantity", name="returned_within_quantity"),
        CheckConstraint("unit_price >= 0 AND unit_cost >= 0 AND line_discount >= 0", name="amounts_nonneg"),
        CheckConstraint("returned_amount >= 0 AND returned_amount <= line_total", name="returned_amount_valid"),
        Index("ix_sale_items_medicine", "medicine_id"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medicine_batches.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    line_discount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
    line_total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    returned_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, server_default="0")
