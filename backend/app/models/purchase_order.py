import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "po_number",
            name="uq_purchase_order_business_po_number",
        ),
        UniqueConstraint(
            "business_id",
            "id",
            name="uq_purchase_order_business_id_id",
        ),
        UniqueConstraint(
            "business_id",
            "idempotency_key",
            name="uq_purchase_order_business_idempotency_key",
        ),
        ForeignKeyConstraint(
            ["business_id", "supplier_id"],
            ["suppliers.business_id", "suppliers.id"],
            ondelete="RESTRICT",
            name="fk_purchase_orders_business_supplier",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_purchase_order_version_positive",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="ck_purchase_order_subtotal_nonnegative",
        ),
        CheckConstraint(
            "tax_amount >= 0",
            name="ck_purchase_order_tax_amount_nonnegative",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_purchase_order_total_amount_nonnegative",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED', 'REQUIRES_REVIEW', 'RECORDED')",
            name="ck_purchase_order_valid_status",
        ),
        Index(
            "ix_purchase_orders_business_status_created",
            "business_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    po_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="DRAFT",
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    currency_code: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="AED",
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
        default=Decimal("0"),
    )

    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
        default=Decimal("0"),
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
        default=Decimal("0"),
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "purchase_order_id"],
            ["purchase_orders.business_id", "purchase_orders.id"],
            ondelete="CASCADE",
            name="fk_po_items_business_purchase_order",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            ondelete="RESTRICT",
            name="fk_po_items_business_product",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_po_item_quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_po_item_unit_price_nonnegative",
        ),
        CheckConstraint(
            "tax_rate >= 0",
            name="ck_po_item_tax_rate_nonnegative",
        ),
        CheckConstraint(
            "line_subtotal >= 0",
            name="ck_po_item_line_subtotal_nonnegative",
        ),
        CheckConstraint(
            "line_tax >= 0",
            name="ck_po_item_line_tax_nonnegative",
        ),
        CheckConstraint(
            "line_total >= 0",
            name="ck_po_item_line_total_nonnegative",
        ),
        Index(
            "ix_purchase_order_items_business_po",
            "business_id",
            "purchase_order_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    product_sku_snapshot: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    product_name_snapshot: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3),
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
    )

    tax_rate: Mapped[Decimal] = mapped_column(
        Numeric(7, 4),
        nullable=False,
        default=Decimal("0"),
    )

    line_subtotal: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
    )

    line_tax: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
        default=Decimal("0"),
    )

    line_total: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
