from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.db.base import Base  # noqa: E402
from app.db.seed import seed_demo_business  # noqa: E402
from app.models import (  # noqa: E402
    ApprovalRequest,
    AuditLog,
    InventoryLocation,
    InventoryMovement,
    InventoryStock,
    Invoice,
    Product,
    PurchaseOrderItem,
    User,
)
from app.services import (  # noqa: E402
    BusinessRuleError,
    PurchaseOrderLineInput,
    calculate_valid_order_quantity,
    compare_suppliers_for_product,
    create_purchase_order_draft,
    decide_approval,
    execute_approved_purchase_order,
    get_invoice_summary,
    get_low_stock_products,
    list_overdue_invoices,
    recommend_reorders_within_budget,
    record_invoice_payment,
    record_stock_movement,
    submit_po_for_approval,
)


@pytest.fixture()
def seeded_db() -> tuple[Session, object]:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        business_id = seed_demo_business(session)
        session.flush()
        yield session, business_id


def test_seed_is_idempotent(seeded_db: tuple[Session, object]) -> None:
    db, business_id = seeded_db
    second_id = seed_demo_business(db)
    assert second_id == business_id


def test_inventory_movements_and_guards(seeded_db: tuple[Session, object]) -> None:
    db, business_id = seeded_db
    product = db.scalar(
        select(Product).where(Product.business_id == business_id, Product.sku == "GS-PB-10K")
    )
    location = db.scalar(
        select(InventoryLocation).where(InventoryLocation.business_id == business_id)
    )
    owner = db.scalar(select(User).where(User.email == "owner@gulfspark.ae"))
    assert product and location and owner

    # Initial stock is 12.000; reserve 5, then fail reserving 8 more
    record_stock_movement(
        db,
        business_id=business_id,
        product_id=product.id,
        location_id=location.id,
        movement_type="STOCK_RESERVED",
        quantity_change=Decimal("5.000"),
        performed_by=owner.id,
    )
    with pytest.raises(BusinessRuleError):
        record_stock_movement(
            db,
            business_id=business_id,
            product_id=product.id,
            location_id=location.id,
            movement_type="STOCK_RESERVED",
            quantity_change=Decimal("8.000"),
        )

    # Cannot sell more than unreserved or drop below reserved
    with pytest.raises(BusinessRuleError):
        record_stock_movement(
            db,
            business_id=business_id,
            product_id=product.id,
            location_id=location.id,
            movement_type="STOCK_SOLD",
            quantity_change=Decimal("-8.000"),
        )

    stock = db.scalar(
        select(InventoryStock).where(
            InventoryStock.business_id == business_id,
            InventoryStock.product_id == product.id,
        )
    )
    assert stock is not None
    assert stock.quantity_on_hand == Decimal("12.000")
    assert stock.quantity_reserved == Decimal("5.000")


def test_low_stock_detection_and_supplier_comparison(seeded_db: tuple[Session, object]) -> None:
    db, business_id = seeded_db
    low_stock = get_low_stock_products(db, business_id)
    skus = [item.sku for item in low_stock]

    # Zero-stock item must come first; healthy items must be excluded
    assert skus[0] == "GS-GAN-65W"
    assert "GS-WALL-20W" not in skus
    assert "GS-CASE-16P" not in skus

    # MOQ + pack size rounding test
    assert calculate_valid_order_quantity(
        Decimal("21"), Decimal("20"), Decimal("10")
    ) == Decimal("30")
    assert calculate_valid_order_quantity(
        Decimal("12"), Decimal("50"), Decimal("25")
    ) == Decimal("50")

    gan = db.scalar(
        select(Product).where(Product.business_id == business_id, Product.sku == "GS-GAN-65W")
    )
    assert gan is not None
    cheapest_first = compare_suppliers_for_product(
        db, business_id, gan.id, Decimal("120"), prioritize_lead_time=False
    )
    fastest_first = compare_suppliers_for_product(
        db, business_id, gan.id, Decimal("120"), prioritize_lead_time=True
    )
    assert cheapest_first[0].supplier_name == "Shenzhen Direct Gulf Hub"
    assert fastest_first[0].supplier_name == "Emirates Express Tech Supply"


def test_aed_10000_budget_recommendation_plan(seeded_db: tuple[Session, object]) -> None:
    db, business_id = seeded_db
    plan = recommend_reorders_within_budget(
        db, business_id, Decimal("10000.0000")
    )
    assert plan.currency_code == "AED"
    assert Decimal("0") < plan.total_allocated <= Decimal("10000.0000")
    assert plan.remaining_budget == Decimal("10000.0000") - plan.total_allocated
    assert len(plan.proposed_orders) >= 1

    # Product without an active eligible supplier must be reported as excluded
    excluded_skus = {item.sku for item in plan.excluded_items}
    assert "GS-TB4-DOCK" in excluded_skus

    # Zero-stock urgent item should be allocated within budget
    ordered_skus = {
        line.sku for po in plan.proposed_orders for line in po.lines
    }
    assert "GS-GAN-65W" in ordered_skus


def test_purchase_order_approval_and_tamper_protection(
    seeded_db: tuple[Session, object],
) -> None:
    db, business_id = seeded_db
    owner = db.scalar(select(User).where(User.email == "owner@gulfspark.ae"))
    manager = db.scalar(select(User).where(User.email == "manager@gulfspark.ae"))
    staff = db.scalar(select(User).where(User.email == "staff@gulfspark.ae"))
    location = db.scalar(
        select(InventoryLocation).where(InventoryLocation.business_id == business_id)
    )
    assert owner and manager and staff and location

    plan = recommend_reorders_within_budget(db, business_id, Decimal("10000.0000"))
    first_draft = plan.proposed_orders[0]
    lines = [
        PurchaseOrderLineInput(
            product_id=line.product_id,
            quantity=line.quantity,
            unit_price=line.unit_price,
            tax_rate=line.tax_rate,
        )
        for line in first_draft.lines
    ]

    # Idempotent draft creation
    po1 = create_purchase_order_draft(
        db,
        business_id=business_id,
        supplier_id=first_draft.supplier_id,
        items=lines,
        created_by=staff.id,
        idempotency_key="demo-po-key-1",
    )
    po2 = create_purchase_order_draft(
        db,
        business_id=business_id,
        supplier_id=first_draft.supplier_id,
        items=lines,
        created_by=staff.id,
        idempotency_key="demo-po-key-1",
    )
    assert po1.id == po2.id

    # Cannot execute before approval
    with pytest.raises(BusinessRuleError):
        execute_approved_purchase_order(
            db,
            business_id=business_id,
            purchase_order_id=po1.id,
            executed_by=owner.id,
        )

    req = submit_po_for_approval(
        db,
        business_id=business_id,
        purchase_order_id=po1.id,
        requested_by=staff.id,
    )

    # STAFF role cannot approve
    with pytest.raises(BusinessRuleError):
        decide_approval(
            db,
            business_id=business_id,
            approval_request_id=req.id,
            decided_by=staff.id,
            decision="APPROVED",
        )

    # Tampering with PO line after submission must invalidate the approval request
    po_item = db.scalar(
        select(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po1.id)
    )
    assert po_item is not None
    original_qty = po_item.quantity
    po_item.quantity = original_qty + Decimal("1.000")
    db.flush()

    with pytest.raises(BusinessRuleError, match="modified after approval submission"):
        decide_approval(
            db,
            business_id=business_id,
            approval_request_id=req.id,
            decided_by=manager.id,
            decision="APPROVED",
        )
    assert req.status == "INVALIDATED"
    assert po1.status == "REQUIRES_REVIEW"

    # Restore valid quantity, re-submit, approve, and execute with stock receipt
    po_item.quantity = original_qty
    po1.version += 1
    db.flush()

    req2 = submit_po_for_approval(
        db,
        business_id=business_id,
        purchase_order_id=po1.id,
        requested_by=staff.id,
    )
    decision = decide_approval(
        db,
        business_id=business_id,
        approval_request_id=req2.id,
        decided_by=manager.id,
        decision="APPROVED",
        comments="Verified against AED 10,000 monthly budget.",
    )
    assert decision.decision == "APPROVED"
    assert po1.status == "APPROVED"

    before_stock = db.scalar(
        select(InventoryStock).where(
            InventoryStock.business_id == business_id,
            InventoryStock.product_id == po_item.product_id,
            InventoryStock.location_id == location.id,
        )
    )
    before_qty = before_stock.quantity_on_hand if before_stock else Decimal("0")

    executed_po = execute_approved_purchase_order(
        db,
        business_id=business_id,
        purchase_order_id=po1.id,
        executed_by=owner.id,
        location_id=location.id,
        receive_stock=True,
    )
    assert executed_po.status == "RECORDED"

    after_stock = db.scalar(
        select(InventoryStock).where(
            InventoryStock.business_id == business_id,
            InventoryStock.product_id == po_item.product_id,
            InventoryStock.location_id == location.id,
        )
    )
    assert after_stock is not None
    assert after_stock.quantity_on_hand == before_qty + po_item.quantity

    audit_actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.business_id == business_id,
                AuditLog.entity_id == po1.id,
            )
        ).all()
    )
    assert {
        "PURCHASE_ORDER_CREATED",
        "PURCHASE_ORDER_SUBMITTED",
        "PURCHASE_ORDER_APPROVED",
        "PURCHASE_ORDER_RECORDED",
    }.issubset(audit_actions)


def test_invoice_monitoring_and_payments(seeded_db: tuple[Session, object]) -> None:
    db, business_id = seeded_db
    manager = db.scalar(select(User).where(User.email == "manager@gulfspark.ae"))
    assert manager is not None

    overdue = list_overdue_invoices(db, business_id)
    overdue_numbers = {inv.invoice_number for inv in overdue}
    assert overdue_numbers == {"INV-2026-0101", "INV-2026-0102"}

    partial_inv = next(inv for inv in overdue if inv.invoice_number == "INV-2026-0101")
    assert partial_inv.paid_amount == Decimal("1500.0000")
    assert partial_inv.outstanding_balance == Decimal("2700.0000")

    # Overpayment rejected
    with pytest.raises(BusinessRuleError, match="exceeds remaining balance"):
        record_invoice_payment(
            db,
            business_id=business_id,
            invoice_id=partial_inv.invoice_id,
            amount=Decimal("2800.0000"),
            payment_date=date.today(),
            recorded_by=manager.id,
        )

    # Exact remaining balance marks PAID and removes from overdue
    record_invoice_payment(
        db,
        business_id=business_id,
        invoice_id=partial_inv.invoice_id,
        amount=Decimal("2700.0000"),
        payment_date=date.today(),
        recorded_by=manager.id,
        reference="WT-AED-FINAL",
    )
    summary = get_invoice_summary(db, business_id, partial_inv.invoice_id)
    assert summary.status == "PAID"
    assert summary.outstanding_balance == Decimal("0")
    assert summary.is_overdue is False

    # Payment on cancelled invoice rejected
    cancelled = db.scalar(
        select(Invoice).where(
            Invoice.business_id == business_id, Invoice.invoice_number == "INV-2026-0104"
        )
    )
    assert cancelled is not None
    with pytest.raises(BusinessRuleError, match="cancelled invoice"):
        record_invoice_payment(
            db,
            business_id=business_id,
            invoice_id=cancelled.id,
            amount=Decimal("100.0000"),
            payment_date=date.today(),
        )
