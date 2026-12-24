import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    InventoryLocation,
    InventoryMovement,
    InventoryStock,
    Product,
    ProductCategory,
    Supplier,
    SupplierProduct,
)

VALID_MOVEMENT_TYPES = {
    "STOCK_RECEIVED",
    "STOCK_SOLD",
    "STOCK_ADJUSTMENT",
    "STOCK_RETURNED",
    "STOCK_RESERVED",
    "STOCK_RELEASED",
}
ELIGIBLE_AVAILABILITY_STATUSES = {"AVAILABLE", "LIMITED"}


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
    avg_daily_sales: Decimal
    days_of_stock_left: Decimal | None
    min_lead_time_days: int | None
    demand_risk: str


@dataclass(frozen=True)
class InventoryProductPosition:
    product_id: uuid.UUID
    sku: str
    name: str
    category_id: uuid.UUID | None
    category_name: str | None
    unit: str
    unit_cost: Decimal | None
    selling_price: Decimal | None
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    available_quantity: Decimal
    reorder_point: Decimal
    target_stock_quantity: Decimal
    is_low_stock: bool
    is_out_of_stock: bool
    avg_daily_sales: Decimal
    days_of_stock_left: Decimal | None
    min_lead_time_days: int | None
    demand_risk: str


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
    created_at: datetime | None = None,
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
        created_at=created_at or datetime.now(timezone.utc),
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


def calculate_sales_velocity_by_product(
    db: Session,
    business_id: uuid.UUID,
    *,
    lookback_days: int = 30,
) -> dict[uuid.UUID, Decimal]:
    """Calculate average daily units sold per product from STOCK_SOLD history."""
    if lookback_days <= 0:
        return {}
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    rows = db.execute(
        select(
            InventoryMovement.product_id,
            func.coalesce(func.sum(func.abs(InventoryMovement.quantity_change)), 0),
        )
        .where(
            InventoryMovement.business_id == business_id,
            InventoryMovement.movement_type == "STOCK_SOLD",
            InventoryMovement.created_at >= cutoff,
        )
        .group_by(InventoryMovement.product_id)
    ).all()

    divisor = Decimal(lookback_days)
    return {
        product_id: (Decimal(total_sold) / divisor).quantize(
            Decimal("0.001"), rounding=ROUND_HALF_UP
        )
        for product_id, total_sold in rows
        if Decimal(total_sold) > 0
    }


def _min_lead_time_by_product(
    db: Session,
    business_id: uuid.UUID,
) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(
            SupplierProduct.product_id,
            func.min(SupplierProduct.lead_time_days),
        )
        .join(
            Supplier,
            (Supplier.id == SupplierProduct.supplier_id)
            & (Supplier.business_id == SupplierProduct.business_id),
        )
        .where(
            SupplierProduct.business_id == business_id,
            Supplier.is_active.is_(True),
            SupplierProduct.availability_status.in_(ELIGIBLE_AVAILABILITY_STATUSES),
        )
        .group_by(SupplierProduct.product_id)
    ).all()
    return {product_id: int(min_lt) for product_id, min_lt in rows if min_lt is not None}


def _classify_demand(
    *,
    available: Decimal,
    reorder_point: Decimal,
    avg_daily_sales: Decimal,
    min_lead_time_days: int | None,
) -> tuple[Decimal | None, str]:
    days_left: Decimal | None = None
    if avg_daily_sales > 0:
        days_left = (max(Decimal("0"), available) / avg_daily_sales).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    if available <= 0:
        return days_left, "OUT_OF_STOCK"
    if (
        days_left is not None
        and min_lead_time_days is not None
        and days_left < Decimal(min_lead_time_days)
    ):
        return days_left, "LEAD_TIME_RISK"
    if available <= reorder_point:
        return days_left, "LOW_STOCK"
    return days_left, "HEALTHY"


def get_inventory_product_positions(
    db: Session,
    business_id: uuid.UUID,
) -> list[InventoryProductPosition]:
    """Return active product balances enriched with 30-day sales velocity and risk."""
    categories = {
        c.id: c.name
        for c in db.scalars(
            select(ProductCategory).where(ProductCategory.business_id == business_id)
        ).all()
    }
    stock_totals: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
    for row in db.scalars(
        select(InventoryStock).where(InventoryStock.business_id == business_id)
    ).all():
        on_hand, reserved = stock_totals.get(row.product_id, (Decimal("0"), Decimal("0")))
        stock_totals[row.product_id] = (
            on_hand + row.quantity_on_hand,
            reserved + row.quantity_reserved,
        )

    velocity_map = calculate_sales_velocity_by_product(db, business_id)
    lead_time_map = _min_lead_time_by_product(db, business_id)

    products = db.scalars(
        select(Product)
        .where(Product.business_id == business_id, Product.is_active.is_(True))
        .order_by(Product.sku.asc())
    ).all()

    positions: list[InventoryProductPosition] = []
    for p in products:
        on_hand, reserved = stock_totals.get(p.id, (Decimal("0"), Decimal("0")))
        available = on_hand - reserved
        avg_daily = velocity_map.get(p.id, Decimal("0.000"))
        min_lt = lead_time_map.get(p.id)
        days_left, demand_risk = _classify_demand(
            available=available,
            reorder_point=p.reorder_point,
            avg_daily_sales=avg_daily,
            min_lead_time_days=min_lt,
        )
        positions.append(
            InventoryProductPosition(
                product_id=p.id,
                sku=p.sku,
                name=p.name,
                category_id=p.category_id,
                category_name=categories.get(p.category_id) if p.category_id else None,
                unit=p.unit,
                unit_cost=p.unit_cost,
                selling_price=p.selling_price,
                on_hand_quantity=on_hand,
                reserved_quantity=reserved,
                available_quantity=available,
                reorder_point=p.reorder_point,
                target_stock_quantity=p.target_stock_quantity,
                is_low_stock=demand_risk != "HEALTHY",
                is_out_of_stock=available <= 0,
                avg_daily_sales=avg_daily,
                days_of_stock_left=days_left,
                min_lead_time_days=min_lt,
                demand_risk=demand_risk,
            )
        )
    return positions


def get_low_stock_products(
    db: Session,
    business_id: uuid.UUID,
) -> list[LowStockItem]:
    """Return active products below reorder_point or at stockout risk before lead time."""
    positions = get_inventory_product_positions(db, business_id)
    low_stock: list[LowStockItem] = []

    for pos in positions:
        if pos.demand_risk == "HEALTHY":
            continue
        reorder_qty = max(Decimal("0"), pos.target_stock_quantity - pos.available_quantity)
        if reorder_qty == 0:
            continue
        if pos.reorder_point > 0:
            shortage_ratio = (pos.reorder_point - pos.available_quantity) / pos.reorder_point
        else:
            shortage_ratio = Decimal("1") if pos.available_quantity <= 0 else Decimal("0")

        low_stock.append(
            LowStockItem(
                product_id=pos.product_id,
                sku=pos.sku,
                name=pos.name,
                on_hand_quantity=pos.on_hand_quantity,
                reserved_quantity=pos.reserved_quantity,
                available_quantity=pos.available_quantity,
                reorder_point=pos.reorder_point,
                target_stock_quantity=pos.target_stock_quantity,
                recommended_reorder_quantity=reorder_qty,
                shortage_ratio=shortage_ratio,
                is_out_of_stock=pos.is_out_of_stock,
                avg_daily_sales=pos.avg_daily_sales,
                days_of_stock_left=pos.days_of_stock_left,
                min_lead_time_days=pos.min_lead_time_days,
                demand_risk=pos.demand_risk,
            )
        )

    # Prioritize out-of-stock, then lead-time stockout risk, then steepest shortage
    low_stock.sort(
        key=lambda item: (
            not item.is_out_of_stock,
            item.demand_risk != "LEAD_TIME_RISK",
            -item.shortage_ratio,
            item.sku,
        )
    )
    return low_stock
