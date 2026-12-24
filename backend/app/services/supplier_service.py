import uuid
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, Supplier, SupplierProduct

ELIGIBLE_AVAILABILITY_STATUSES = {"AVAILABLE", "LIMITED"}
MONEY_QUANTUM = Decimal("0.0001")


@dataclass(frozen=True)
class EvaluatedSupplierOffer:
    supplier_product_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_name: str
    product_id: uuid.UUID
    unit_price: Decimal
    minimum_order_quantity: Decimal
    pack_size: Decimal
    lead_time_days: int
    availability_status: str
    requested_quantity: Decimal
    order_quantity: Decimal
    estimated_subtotal: Decimal
    is_preferred_supplier: bool


def calculate_valid_order_quantity(
    desired_quantity: Decimal,
    minimum_order_quantity: Decimal,
    pack_size: Decimal,
) -> Decimal:
    """Round desired_quantity up to satisfy MOQ and pack_size multiples."""
    base_qty = max(desired_quantity, minimum_order_quantity)
    if pack_size <= Decimal("0"):
        return base_qty
    packs_needed = (base_qty / pack_size).to_integral_value(rounding=ROUND_CEILING)
    return packs_needed * pack_size


def compare_suppliers_for_product(
    db: Session,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    desired_quantity: Decimal,
    *,
    prioritize_lead_time: bool = False,
    excluded_supplier_names: list[str] | None = None,
    included_supplier_names: list[str] | None = None,
) -> list[EvaluatedSupplierOffer]:
    """Evaluate active supplier offers for a product and rank by cost or lead time."""
    product = db.scalar(
        select(Product).where(Product.id == product_id, Product.business_id == business_id)
    )
    if product is None:
        return []

    rows = db.execute(
        select(SupplierProduct, Supplier)
        .join(
            Supplier,
            (Supplier.id == SupplierProduct.supplier_id)
            & (Supplier.business_id == SupplierProduct.business_id),
        )
        .where(
            SupplierProduct.business_id == business_id,
            SupplierProduct.product_id == product_id,
            Supplier.is_active.is_(True),
            SupplierProduct.availability_status.in_(ELIGIBLE_AVAILABILITY_STATUSES),
        )
    ).all()

    excluded = [name.lower().strip() for name in (excluded_supplier_names or []) if name.strip()]
    included = [name.lower().strip() for name in (included_supplier_names or []) if name.strip()]

    offers: list[EvaluatedSupplierOffer] = []
    for sp, supplier in rows:
        sup_lower = supplier.name.lower()
        if excluded and any(ex in sup_lower for ex in excluded):
            continue
        if included and not any(inc in sup_lower for inc in included):
            continue

        order_qty = calculate_valid_order_quantity(
            desired_quantity=desired_quantity,
            minimum_order_quantity=sp.minimum_order_quantity,
            pack_size=sp.pack_size,
        )
        subtotal = (order_qty * sp.unit_price).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        offers.append(
            EvaluatedSupplierOffer(
                supplier_product_id=sp.id,
                supplier_id=supplier.id,
                supplier_name=supplier.name,
                product_id=product_id,
                unit_price=sp.unit_price,
                minimum_order_quantity=sp.minimum_order_quantity,
                pack_size=sp.pack_size,
                lead_time_days=sp.lead_time_days,
                availability_status=sp.availability_status,
                requested_quantity=desired_quantity,
                order_quantity=order_qty,
                estimated_subtotal=subtotal,
                is_preferred_supplier=(product.preferred_supplier_id == supplier.id),
            )
        )

    if prioritize_lead_time:
        offers.sort(
            key=lambda o: (
                o.lead_time_days,
                o.unit_price,
                o.estimated_subtotal,
                not o.is_preferred_supplier,
            )
        )
    else:
        offers.sort(
            key=lambda o: (
                o.unit_price,
                o.lead_time_days,
                o.estimated_subtotal,
                not o.is_preferred_supplier,
            )
        )
    return offers
