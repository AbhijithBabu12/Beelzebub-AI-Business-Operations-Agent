import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    ApprovalRequest,
    AuditLog,
    Business,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
)
from app.services.inventory_service import (
    BusinessRuleError,
    NotFoundError,
    get_inventory_product_positions,
    get_low_stock_products,
)
from app.services.supplier_service import (
    MONEY_QUANTUM,
    EvaluatedSupplierOffer,
    compare_suppliers_for_product,
)

DEFAULT_TAX_RATE = Decimal("0.0500")


@dataclass(frozen=True)
class PurchaseOrderLineInput:
    product_id: uuid.UUID
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal = DEFAULT_TAX_RATE


@dataclass(frozen=True)
class RecommendedLine:
    product_id: uuid.UUID
    sku: str
    product_name: str
    supplier_id: uuid.UUID
    supplier_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    line_tax: Decimal
    line_total: Decimal
    lead_time_days: int
    minimum_order_quantity: Decimal
    pack_size: Decimal
    is_out_of_stock: bool
    note: str | None = None


@dataclass(frozen=True)
class ExcludedRecommendation:
    product_id: uuid.UUID
    sku: str
    product_name: str
    desired_quantity: Decimal
    reason: str


@dataclass(frozen=True)
class ProposedPurchaseOrder:
    supplier_id: uuid.UUID
    supplier_name: str
    currency_code: str
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    max_lead_time_days: int
    lines: list[RecommendedLine] = field(default_factory=list)


@dataclass(frozen=True)
class BudgetRecommendationPlan:
    currency_code: str
    budget: Decimal
    total_allocated: Decimal
    remaining_budget: Decimal
    proposed_orders: list[ProposedPurchaseOrder]
    excluded_items: list[ExcludedRecommendation]


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def compute_po_content_hash(
    po: PurchaseOrder,
    items: list[PurchaseOrderItem],
) -> str:
    """Build a canonical SHA-256 hash of a purchase order version and its lines."""
    canonical_items = sorted(
        [
            {
                "product_id": str(item.product_id),
                "product_sku_snapshot": item.product_sku_snapshot,
                "quantity": f"{Decimal(item.quantity):.3f}",
                "unit_price": f"{Decimal(item.unit_price):.4f}",
                "tax_rate": f"{Decimal(item.tax_rate):.4f}",
                "line_subtotal": f"{Decimal(item.line_subtotal):.4f}",
                "line_tax": f"{Decimal(item.line_tax):.4f}",
                "line_total": f"{Decimal(item.line_total):.4f}",
            }
            for item in items
        ],
        key=lambda row: (row["product_id"], row["quantity"], row["unit_price"]),
    )
    payload = {
        "business_id": str(po.business_id),
        "supplier_id": str(po.supplier_id),
        "po_number": po.po_number,
        "version": po.version,
        "currency_code": po.currency_code,
        "subtotal": f"{Decimal(po.subtotal):.4f}",
        "tax_amount": f"{Decimal(po.tax_amount):.4f}",
        "total_amount": f"{Decimal(po.total_amount):.4f}",
        "items": canonical_items,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def _fit_offer_to_budget(
    offer: EvaluatedSupplierOffer,
    remaining_budget: Decimal,
    tax_rate: Decimal,
) -> tuple[Decimal, Decimal, Decimal, Decimal, str | None] | None:
    """Compute exact PO line amounts if full or MOQ-valid partial quantity fits budget."""
    unit_gross = offer.unit_price * (Decimal("1") + tax_rate)
    min_gross = _quantize_money(offer.minimum_order_quantity * unit_gross)
    if min_gross > remaining_budget:
        return None

    full_subtotal = _quantize_money(offer.order_quantity * offer.unit_price)
    full_tax = _quantize_money(full_subtotal * tax_rate)
    full_total = full_subtotal + full_tax
    if full_total <= remaining_budget:
        return offer.order_quantity, full_subtotal, full_tax, full_total, None

    if unit_gross <= 0:
        return None
    max_affordable_qty = remaining_budget / unit_gross
    pack_count = (max_affordable_qty / offer.pack_size).to_integral_value(rounding=ROUND_FLOOR)
    scaled_qty = pack_count * offer.pack_size
    if scaled_qty < offer.minimum_order_quantity:
        return None

    scaled_subtotal = _quantize_money(scaled_qty * offer.unit_price)
    scaled_tax = _quantize_money(scaled_subtotal * tax_rate)
    scaled_total = scaled_subtotal + scaled_tax
    if scaled_total > remaining_budget:
        return None

    note = (
        f"Reduced from {offer.order_quantity} to {scaled_qty} units to fit remaining budget."
    )
    return scaled_qty, scaled_subtotal, scaled_tax, scaled_total, note


def recommend_reorders_within_budget(
    db: Session,
    business_id: uuid.UUID,
    budget: Decimal,
    *,
    tax_rate: Decimal = DEFAULT_TAX_RATE,
    prioritize_fast_for_out_of_stock: bool = True,
    excluded_supplier_names: list[str] | None = None,
    included_supplier_names: list[str] | None = None,
) -> BudgetRecommendationPlan:
    """Select and group supplier reorder lines deterministically within a fixed budget."""
    if budget < 0:
        raise BusinessRuleError("Budget must be nonnegative.")

    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    low_stock_items = get_low_stock_products(db, business_id)
    remaining = _quantize_money(budget)
    lines_by_supplier: dict[uuid.UUID, list[RecommendedLine]] = {}
    excluded: list[ExcludedRecommendation] = []

    for item in low_stock_items:
        offers = compare_suppliers_for_product(
            db,
            business_id,
            item.product_id,
            item.recommended_reorder_quantity,
            prioritize_lead_time=(prioritize_fast_for_out_of_stock and item.is_out_of_stock),
            excluded_supplier_names=excluded_supplier_names,
            included_supplier_names=included_supplier_names,
        )
        if not offers:
            excluded.append(
                ExcludedRecommendation(
                    product_id=item.product_id,
                    sku=item.sku,
                    product_name=item.name,
                    desired_quantity=item.recommended_reorder_quantity,
                    reason="No eligible active supplier offer available.",
                )
            )
            continue

        chosen_offer: EvaluatedSupplierOffer | None = None
        chosen_amounts: tuple[Decimal, Decimal, Decimal, Decimal, str | None] | None = None
        for offer in offers:
            fitted = _fit_offer_to_budget(offer, remaining, tax_rate)
            if fitted is not None:
                chosen_offer = offer
                chosen_amounts = fitted
                break

        if chosen_offer is None or chosen_amounts is None:
            cheapest = min(offers, key=lambda o: o.minimum_order_quantity * o.unit_price)
            min_cost = _quantize_money(
                cheapest.minimum_order_quantity * cheapest.unit_price * (Decimal("1") + tax_rate)
            )
            excluded.append(
                ExcludedRecommendation(
                    product_id=item.product_id,
                    sku=item.sku,
                    product_name=item.name,
                    desired_quantity=item.recommended_reorder_quantity,
                    reason=(
                        f"Insufficient remaining budget ({remaining} {business.currency_code}); "
                        f"minimum order requires {min_cost} {business.currency_code}."
                    ),
                )
            )
            continue

        qty, subtotal, tax_amt, total, note = chosen_amounts
        remaining = remaining - total
        lines_by_supplier.setdefault(chosen_offer.supplier_id, []).append(
            RecommendedLine(
                product_id=item.product_id,
                sku=item.sku,
                product_name=item.name,
                supplier_id=chosen_offer.supplier_id,
                supplier_name=chosen_offer.supplier_name,
                quantity=qty,
                unit_price=chosen_offer.unit_price,
                tax_rate=tax_rate,
                line_subtotal=subtotal,
                line_tax=tax_amt,
                line_total=total,
                lead_time_days=chosen_offer.lead_time_days,
                minimum_order_quantity=chosen_offer.minimum_order_quantity,
                pack_size=chosen_offer.pack_size,
                is_out_of_stock=item.is_out_of_stock,
                note=note,
            )
        )

    proposed_orders: list[ProposedPurchaseOrder] = []
    for supplier_id, supplier_lines in lines_by_supplier.items():
        po_subtotal = sum((line.line_subtotal for line in supplier_lines), Decimal("0"))
        po_tax = sum((line.line_tax for line in supplier_lines), Decimal("0"))
        po_total = sum((line.line_total for line in supplier_lines), Decimal("0"))
        proposed_orders.append(
            ProposedPurchaseOrder(
                supplier_id=supplier_id,
                supplier_name=supplier_lines[0].supplier_name,
                currency_code=business.currency_code,
                subtotal=_quantize_money(po_subtotal),
                tax_amount=_quantize_money(po_tax),
                total_amount=_quantize_money(po_total),
                max_lead_time_days=max(line.lead_time_days for line in supplier_lines),
                lines=supplier_lines,
            )
        )

    proposed_orders.sort(key=lambda po: (-po.total_amount, po.supplier_name))
    total_allocated = _quantize_money(budget - remaining)
    return BudgetRecommendationPlan(
        currency_code=business.currency_code,
        budget=_quantize_money(budget),
        total_allocated=total_allocated,
        remaining_budget=_quantize_money(remaining),
        proposed_orders=proposed_orders,
        excluded_items=excluded,
    )


def _generate_next_po_number(db: Session, business_id: uuid.UUID) -> str:
    year = datetime.now(timezone.utc).year
    count = db.scalar(
        select(func.count(PurchaseOrder.id)).where(PurchaseOrder.business_id == business_id)
    )
    seq = (count or 0) + 1
    return f"PO-{year}-{seq:04d}"


def create_purchase_order_draft(
    db: Session,
    *,
    business_id: uuid.UUID,
    supplier_id: uuid.UUID,
    items: list[PurchaseOrderLineInput],
    created_by: uuid.UUID,
    notes: str | None = None,
    idempotency_key: str | None = None,
    workflow_id: uuid.UUID | None = None,
    actor_type: str = "USER",
) -> PurchaseOrder:
    """Create a PurchaseOrder draft with deterministic totals and idempotency."""
    if not items:
        raise BusinessRuleError("Purchase order must contain at least one line item.")

    if idempotency_key:
        existing = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.business_id == business_id,
                PurchaseOrder.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    supplier = db.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.business_id == business_id)
    )
    if supplier is None:
        raise NotFoundError(f"Supplier {supplier_id} not found for business {business_id}.")
    if not supplier.is_active:
        raise BusinessRuleError(f"Supplier {supplier.name} is inactive.")

    product_ids = {item.product_id for item in items}
    products = {
        p.id: p
        for p in db.scalars(
            select(Product).where(
                Product.business_id == business_id,
                Product.id.in_(product_ids),
            )
        ).all()
    }
    if len(products) != len(product_ids):
        raise NotFoundError("One or more products do not belong to this business.")

    po = PurchaseOrder(
        business_id=business_id,
        supplier_id=supplier_id,
        po_number=_generate_next_po_number(db, business_id),
        status="DRAFT",
        version=1,
        currency_code=business.currency_code,
        subtotal=Decimal("0"),
        tax_amount=Decimal("0"),
        total_amount=Decimal("0"),
        notes=notes,
        idempotency_key=idempotency_key,
        created_by=created_by,
    )
    db.add(po)
    db.flush()

    po_subtotal = Decimal("0")
    po_tax = Decimal("0")
    po_total = Decimal("0")

    for line in items:
        if line.quantity <= 0 or line.unit_price < 0 or line.tax_rate < 0:
            raise BusinessRuleError("Line item quantity must be positive and prices/tax nonnegative.")
        product = products[line.product_id]
        line_sub = _quantize_money(line.quantity * line.unit_price)
        line_tx = _quantize_money(line_sub * line.tax_rate)
        line_tot = line_sub + line_tx
        po_subtotal += line_sub
        po_tax += line_tx
        po_total += line_tot
        db.add(
            PurchaseOrderItem(
                business_id=business_id,
                purchase_order_id=po.id,
                product_id=product.id,
                product_sku_snapshot=product.sku,
                product_name_snapshot=product.name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                tax_rate=line.tax_rate,
                line_subtotal=line_sub,
                line_tax=line_tx,
                line_total=line_tot,
            )
        )

    po.subtotal = _quantize_money(po_subtotal)
    po.tax_amount = _quantize_money(po_tax)
    po.total_amount = _quantize_money(po_total)
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=created_by,
            actor_type=actor_type,
            action="PURCHASE_ORDER_CREATED",
            entity_type="purchase_order",
            entity_id=po.id,
            new_state={
                "po_number": po.po_number,
                "status": po.status,
                "version": po.version,
                "total_amount": str(po.total_amount),
            },
            workflow_id=workflow_id,
        )
    )
    db.flush()
    return po


def plan_quick_draft_po_for_product(
    db: Session,
    *,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    supplier_id: uuid.UUID,
    tax_rate: Decimal = DEFAULT_TAX_RATE,
) -> tuple[PurchaseOrderLineInput, str]:
    """Compute a budget-, MOQ-, and pack-valid PO line from an eligible supplier offer."""
    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    positions = get_inventory_product_positions(db, business_id)
    pos = next((item for item in positions if item.product_id == product_id), None)
    if pos is None:
        raise NotFoundError("Product not found for this business.")

    deficit = pos.target_stock_quantity - pos.available_quantity
    desired = deficit if deficit > Decimal("0") else Decimal("1")

    offers = compare_suppliers_for_product(
        db,
        business_id,
        product_id,
        desired,
    )
    offer = next((o for o in offers if o.supplier_id == supplier_id), None)
    if offer is None:
        raise BusinessRuleError(
            "No eligible active offer from this supplier for the selected product."
        )

    order_qty = offer.order_quantity
    note = f"Proactive restock draft from supplier offer ({offer.supplier_name})."

    if business.purchasing_budget is not None:
        budget = _quantize_money(business.purchasing_budget)
        fitted = _fit_offer_to_budget(offer, budget, tax_rate)
        if fitted is None:
            min_total = _quantize_money(
                offer.minimum_order_quantity * offer.unit_price * (Decimal("1") + tax_rate)
            )
            raise BusinessRuleError(
                f"Saved purchasing budget ({business.currency_code} {budget:,.2f}) is below "
                f"the minimum MOQ order total ({business.currency_code} {min_total:,.2f} incl. tax)."
            )
        order_qty, _sub, _tx, _tot, fitted_note = fitted
        if fitted_note:
            note = f"{note} {fitted_note}"

    return (
        PurchaseOrderLineInput(
            product_id=product_id,
            quantity=order_qty,
            unit_price=offer.unit_price,
            tax_rate=tax_rate,
        ),
        note,
    )


def update_purchase_order_items(
    db: Session,
    *,
    business_id: uuid.UUID,
    purchase_order_id: uuid.UUID,
    items: list[PurchaseOrderLineInput],
    updated_by: uuid.UUID,
    notes: str | None = None,
) -> PurchaseOrder:
    """Edit a PO's items, bump its version, and invalidate any pending approval."""
    if not items:
        raise BusinessRuleError("Purchase order must contain at least one line item.")

    po = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.id == purchase_order_id,
            PurchaseOrder.business_id == business_id,
        )
        .with_for_update()
    )
    if po is None:
        raise NotFoundError(f"PurchaseOrder {purchase_order_id} not found.")
    if po.status not in {"DRAFT", "PENDING_APPROVAL", "REQUIRES_REVIEW"}:
        raise BusinessRuleError(f"Cannot edit PO in status {po.status}.")

    product_ids = {item.product_id for item in items}
    products = {
        p.id: p
        for p in db.scalars(
            select(Product).where(
                Product.business_id == business_id,
                Product.id.in_(product_ids),
            )
        ).all()
    }
    if len(products) != len(product_ids):
        raise NotFoundError("One or more products do not belong to this business.")

    previous_state = {
        "status": po.status,
        "version": po.version,
        "total_amount": str(po.total_amount),
    }

    existing_items = db.scalars(
        select(PurchaseOrderItem).where(
            PurchaseOrderItem.business_id == business_id,
            PurchaseOrderItem.purchase_order_id == po.id,
        )
    ).all()
    for old_item in existing_items:
        db.delete(old_item)
    db.flush()

    po_subtotal = Decimal("0")
    po_tax = Decimal("0")
    po_total = Decimal("0")
    for line in items:
        if line.quantity <= 0 or line.unit_price < 0 or line.tax_rate < 0:
            raise BusinessRuleError("Line item quantity must be positive and prices/tax nonnegative.")
        product = products[line.product_id]
        line_sub = _quantize_money(line.quantity * line.unit_price)
        line_tx = _quantize_money(line_sub * line.tax_rate)
        line_tot = line_sub + line_tx
        po_subtotal += line_sub
        po_tax += line_tx
        po_total += line_tot
        db.add(
            PurchaseOrderItem(
                business_id=business_id,
                purchase_order_id=po.id,
                product_id=product.id,
                product_sku_snapshot=product.sku,
                product_name_snapshot=product.name,
                quantity=line.quantity,
                unit_price=line.unit_price,
                tax_rate=line.tax_rate,
                line_subtotal=line_sub,
                line_tax=line_tx,
                line_total=line_tot,
            )
        )

    now = datetime.now(timezone.utc)
    if po.status == "PENDING_APPROVAL":
        pending_reqs = db.scalars(
            select(ApprovalRequest).where(
                ApprovalRequest.business_id == business_id,
                ApprovalRequest.purchase_order_id == po.id,
                ApprovalRequest.status == "PENDING",
            )
        ).all()
        for req in pending_reqs:
            req.status = "INVALIDATED"
            req.resolved_at = now
        po.status = "REQUIRES_REVIEW"

    po.version += 1
    po.subtotal = _quantize_money(po_subtotal)
    po.tax_amount = _quantize_money(po_tax)
    po.total_amount = _quantize_money(po_total)
    if notes is not None:
        po.notes = notes
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=updated_by,
            actor_type="USER",
            action="PURCHASE_ORDER_UPDATED",
            entity_type="purchase_order",
            entity_id=po.id,
            previous_state=previous_state,
            new_state={
                "status": po.status,
                "version": po.version,
                "total_amount": str(po.total_amount),
            },
        )
    )
    db.flush()
    return po


def plan_quick_draft_po_for_product(
    db: Session,
    *,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    supplier_id: uuid.UUID,
    tax_rate: Decimal = DEFAULT_TAX_RATE,
) -> tuple[PurchaseOrderLineInput, str]:
    """Compute a budget-, MOQ-, and pack-valid PO line from an eligible supplier offer."""
    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    positions = get_inventory_product_positions(db, business_id)
    pos = next((item for item in positions if item.product_id == product_id), None)
    if pos is None:
        raise NotFoundError("Product not found for this business.")

    deficit = pos.target_stock_quantity - pos.available_quantity
    desired = deficit if deficit > Decimal("0") else Decimal("1")

    offers = compare_suppliers_for_product(
        db,
        business_id,
        product_id,
        desired,
    )
    offer = next((o for o in offers if o.supplier_id == supplier_id), None)
    if offer is None:
        raise BusinessRuleError(
            "No eligible active offer from this supplier for the selected product."
        )

    order_qty = offer.order_quantity
    note = f"Proactive restock draft from supplier offer ({offer.supplier_name})."

    if business.purchasing_budget is not None:
        budget = _quantize_money(business.purchasing_budget)
        fitted = _fit_offer_to_budget(offer, budget, tax_rate)
        if fitted is None:
            min_total = _quantize_money(
                offer.minimum_order_quantity * offer.unit_price * (Decimal("1") + tax_rate)
            )
            raise BusinessRuleError(
                f"Saved purchasing budget ({business.currency_code} {budget:,.2f}) is below "
                f"the minimum MOQ order total ({business.currency_code} {min_total:,.2f} incl. tax)."
            )
        order_qty, _sub, _tx, _tot, fitted_note = fitted
        if fitted_note:
            note = f"{note} {fitted_note}"

    return (
        PurchaseOrderLineInput(
            product_id=product_id,
            quantity=order_qty,
            unit_price=offer.unit_price,
            tax_rate=tax_rate,
        ),
        note,
    )
