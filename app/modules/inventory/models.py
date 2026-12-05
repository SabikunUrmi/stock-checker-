import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

TRANSACTION_TYPES = (
    "receive", "sale", "sale_return", "sale_cancel", "adjustment",
    "transfer_in", "transfer_out", "expiry_removal", "supplier_return",
)


class MedicineBatch(IdMixin, TimestampMixin, Base):
    __tablename__ = "medicine_batches"
    __table_args__ = (
        UniqueConstraint("branch_id", "medicine_id", "batch_number", name="uq_medicine_batches_branch_medicine_batch"),
        CheckConstraint("current_quantity >= 0", name="current_qty_nonneg"),
        CheckConstraint("initial_quantity > 0", name="initial_qty_positive"),
        CheckConstraint("purchase_price >= 0 AND selling_price >= 0", name="prices_nonneg"),
        CheckConstraint("manufacturing_date IS NULL OR manufacturing_date < expiry_date", name="mfg_before_expiry"),
        Index("ix_medicine_batches_org_branch_medicine", "organization_id", "branch_id", "medicine_id"),
        Index("ix_medicine_batches_org_expiry", "organization_id", "expiry_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL")
    )
    batch_number: Mapped[str] = mapped_column(String(60), nullable=False)
    manufacturing_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    purchase_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    selling_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    initial_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    current_quantity: Mapped[int] = mapped_column(Integer, nullable=False)


class InventoryTransaction(IdMixin, Base):
    """Append-only stock ledger. Every change to a batch quantity has exactly one row here."""

    __tablename__ = "inventory_transactions"
    __table_args__ = (
        CheckConstraint("quantity_delta <> 0", name="delta_nonzero"),
        CheckConstraint("quantity_after >= 0", name="after_nonneg"),
        CheckConstraint(
            "type in ('receive','sale','sale_return','sale_cancel','adjustment','transfer_in','transfer_out',"
            "'expiry_removal','supplier_return')", name="type_valid"),
        Index("ix_inventory_transactions_org_branch_time", "organization_id", "branch_id", "occurred_at"),
        Index("ix_inventory_transactions_batch", "batch_id"),
        Index("ix_inventory_transactions_reference", "reference_type", "reference_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medicine_batches.id", ondelete="RESTRICT"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[float | None] = mapped_column(Numeric(14, 2))
    reference_type: Mapped[str | None] = mapped_column(String(30))
    reference_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
