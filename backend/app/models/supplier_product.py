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
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SupplierProduct(Base):
    __tablename__ = "supplier_products"

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "supplier_id",
            "product_id",
            name="uq_supplier_product_business_supplier_product",
        ),
        ForeignKeyConstraint(
            ["business_id", "supplier_id"],
            ["suppliers.business_id", "suppliers.id"],
            ondelete="CASCADE",
            name="fk_supplier_products_business_supplier",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            ondelete="CASCADE",
            name="fk_supplier_products_business_product",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_supplier_product_unit_price_nonnegative",
        ),
        CheckConstraint(
            "minimum_order_quantity > 0",
            name="ck_supplier_product_moq_positive",
        ),
        CheckConstraint(
            "pack_size > 0",
            name="ck_supplier_product_pack_size_positive",
        ),
        CheckConstraint(
            "lead_time_days >= 0",
            name="ck_supplier_product_lead_time_nonnegative",
        ),
        CheckConstraint(
            "availability_status IN ('AVAILABLE', 'LIMITED', 'UNAVAILABLE', 'DISCONTINUED')",
            name="ck_supplier_product_availability_status",
        ),
        Index(
            "ix_supplier_products_business_product_supplier",
            "business_id",
            "product_id",
            "supplier_id",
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

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    supplier_sku: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
    )

    minimum_order_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3),
        nullable=False,
        default=Decimal("1"),
    )

    pack_size: Mapped[Decimal] = mapped_column(
        Numeric(18, 3),
        nullable=False,
        default=Decimal("1"),
    )

    lead_time_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    availability_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="AVAILABLE",
    )

    price_effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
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
