import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    InventoryLocation,
    InventoryMovement,
    InventoryStock,
    Product,
)

VALID_MOVEMENT_TYPES = {
    "STOCK_RECEIVED",
    "STOCK_SOLD",
    "STOCK_ADJUSTMENT",
    "STOCK_RETURNED",
    "STOCK_RESERVED",
    "STOCK_RELEASED",
}


class BusinessRuleError(ValueError):
    """Raised when an operation violates deterministic business invariants."""


class NotFoundError(LookupError):
    """Raised when a scoped business entity cannot be found."""


@dataclass(frozen=True)
class LowStockItem:
    product_id: uuid.UUID
    sku: str
    name: str
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    available_quantity: Decimal
    reorder_point: Decimal
    target_stock_quantity: Decimal
    recommended_reorder_quantity: Decimal
    shortage_ratio: Decimal
    is_out_of_stock: bool


def _get_or_lock_stock(
    db: Session,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    location_id: uuid.UUID,
) -> InventoryStock:
    """Fetch and row-lock the InventoryStock record, creating it if absent."""
    product = db.scalar(
        select(Product).where(Product.id == product_id, Product.business_id == business_id)
    )
    if product is None:
        raise NotFoundError(f"Product {product_id} not found for business {business_id}.")

    location = db.scalar(
        select(InventoryLocation).where(
            InventoryLocation.id == location_id,
            InventoryLocation.business_id == business_id,
        )
    )
    if location is None:
        raise NotFoundError(f"Location {location_id} not found for business {business_id}.")

    stock = db.scalar(
        select(InventoryStock)
        .where(
            InventoryStock.business_id == business_id,
            InventoryStock.product_id == product_id,
            InventoryStock.location_id == location_id,
        )
        .with_for_update()
    )
    if stock is None:
        stock = InventoryStock(
            business_id=business_id,
            product_id=product_id,
            location_id=location_id,
            quantity_on_hand=Decimal("0"),
            quantity_reserved=Decimal("0"),
        )
        db.add(stock)
        db.flush()
    return stock


def record_stock_movement(
    db: Session,
    *,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    location_id: uuid.UUID,
    movement_type: str,
    quantity_change: Decimal,
    performed_by: uuid.UUID | None = None,
    reference_type: str | None = None,
    reference_id: uuid.UUID | None = None,
    notes: str | None = None,
) -> InventoryMovement:
    """Atomically record an append-only inventory movement and update stock balance."""
    if movement_type not in VALID_MOVEMENT_TYPES:
        raise BusinessRuleError(f"Unsupported movement_type: {movement_type}.")
    if quantity_change == 0:
        raise BusinessRuleError("quantity_change must be non-zero.")

    stock = _get_or_lock_stock(db, business_id, product_id, location_id)
    previous_on_hand = stock.quantity_on_hand
    previous_reserved = stock.quantity_reserved

    if movement_type == "STOCK_RESERVED":
        new_reserved = stock.quantity_reserved + quantity_change
        if quantity_change <= 0 or new_reserved > stock.quantity_on_hand:
            raise BusinessRuleError("Insufficient available stock to reserve.")
        stock.quantity_reserved = new_reserved
    elif movement_type == "STOCK_RELEASED":
        if quantity_change <= 0 or stock.quantity_reserved < quantity_change:
            raise BusinessRuleError("Cannot release more stock than currently reserved.")
        stock.quantity_reserved = stock.quantity_reserved - quantity_change
    else:
        new_on_hand = stock.quantity_on_hand + quantity_change
        if new_on_hand < 0:
            raise BusinessRuleError("Stock on hand cannot become negative.")
        if new_on_hand < stock.quantity_reserved:
            raise BusinessRuleError("On-hand stock cannot drop below reserved quantity.")
        stock.quantity_on_hand = new_on_hand

    movement = InventoryMovement(
        business_id=business_id,
        product_id=product_id,
        location_id=location_id,
        movement_type=movement_type,
        quantity_change=quantity_change,
        reference_type=reference_type,
        reference_id=reference_id,
        notes=notes,
        performed_by=performed_by,
    )
    db.add(movement)
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=performed_by,
            actor_type="USER" if performed_by else "SYSTEM",
            action="INVENTORY_ADJUSTED",
            entity_type="inventory_stock",
            entity_id=stock.id,
            previous_state={
                "quantity_on_hand": str(previous_on_hand),
                "quantity_reserved": str(previous_reserved),
            },
            new_state={
                "quantity_on_hand": str(stock.quantity_on_hand),
                "quantity_reserved": str(stock.quantity_reserved),
                "movement_id": str(movement.id),
                "movement_type": movement_type,
            },
        )
    )
    db.flush()
    return movement


def get_low_stock_products(
    db: Session,
    business_id: uuid.UUID,
) -> list[LowStockItem]:
    """Return active products whose total available stock is at or below reorder_point."""
    products = db.scalars(
        select(Product).where(Product.business_id == business_id, Product.is_active.is_(True))
    ).all()
    stock_rows = db.scalars(
        select(InventoryStock).where(InventoryStock.business_id == business_id)
    ).all()

    totals_by_product: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
    for row in stock_rows:
        on_hand, reserved = totals_by_product.get(row.product_id, (Decimal("0"), Decimal("0")))
        totals_by_product[row.product_id] = (
            on_hand + row.quantity_on_hand,
            reserved + row.quantity_reserved,
        )

    low_stock: list[LowStockItem] = []
    for product in products:
        on_hand, reserved = totals_by_product.get(product.id, (Decimal("0"), Decimal("0")))
        available = on_hand - reserved
        if available <= product.reorder_point:
            reorder_qty = max(Decimal("0"), product.target_stock_quantity - available)
            if reorder_qty == 0:
                continue
            if product.reorder_point > 0:
                shortage_ratio = (product.reorder_point - available) / product.reorder_point
            else:
                shortage_ratio = Decimal("1") if available <= 0 else Decimal("0")
            low_stock.append(
                LowStockItem(
                    product_id=product.id,
                    sku=product.sku,
                    name=product.name,
                    on_hand_quantity=on_hand,
                    reserved_quantity=reserved,
                    available_quantity=available,
                    reorder_point=product.reorder_point,
                    target_stock_quantity=product.target_stock_quantity,
                    recommended_reorder_quantity=reorder_qty,
                    shortage_ratio=shortage_ratio,
                    is_out_of_stock=available <= 0,
                )
            )

    # Prioritize out-of-stock first, then steepest relative shortage below reorder_point
    low_stock.sort(key=lambda item: (not item.is_out_of_stock, -item.shortage_ratio, item.sku))
    return low_stock
