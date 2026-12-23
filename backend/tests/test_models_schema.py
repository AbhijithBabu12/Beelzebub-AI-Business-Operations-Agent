from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Ensure backend/ is on sys.path when pytest runs from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.db.base import Base  # noqa: E402
from app.models import (  # noqa: E402
    ApprovalDecision,
    ApprovalRequest,
    AuditLog,
    Business,
    BusinessMembership,
    Customer,
    InventoryLocation,
    InventoryMovement,
    InventoryStock,
    Invoice,
    InvoicePayment,
    Product,
    ProductCategory,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierProduct,
    User,
    Workflow,
    WorkflowEvent,
)


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _seed_two_businesses(session: Session) -> dict:
    biz_a = Business(name="Desert Tech Trading LLC", industry="Electronics", currency_code="AED")
    biz_b = Business(name="Oasis Gadgets Co", industry="Electronics", currency_code="AED")
    user = User(email="owner@deserttech.ae", full_name="Tariq Al Mansoori", hashed_password="hash")
    session.add_all([biz_a, biz_b, user])
    session.flush()

    cat_a = ProductCategory(business_id=biz_a.id, name="Cables & Adapters")
    cat_b = ProductCategory(business_id=biz_b.id, name="Audio")
    loc_a = InventoryLocation(business_id=biz_a.id, name="Dubai Main Warehouse")
    loc_b = InventoryLocation(business_id=biz_b.id, name="Abu Dhabi Hub")
    sup_a = Supplier(business_id=biz_a.id, name="Gulf Wholesale Electronics")
    sup_b = Supplier(business_id=biz_b.id, name="Red Sea Imports")
    session.add_all([cat_a, cat_b, loc_a, loc_b, sup_a, sup_b])
    session.flush()

    prod_a = Product(
        business_id=biz_a.id,
        category_id=cat_a.id,
        preferred_supplier_id=sup_a.id,
        name="USB-C Braided Cable 2m",
        sku="ACC-USBC-2M",
        unit_cost=Decimal("12.5000"),
        selling_price=Decimal("29.0000"),
        reorder_point=Decimal("50.000"),
        target_stock_quantity=Decimal("200.000"),
    )
    prod_b = Product(
        business_id=biz_b.id,
        category_id=cat_b.id,
        preferred_supplier_id=sup_b.id,
        name="Wireless Earbuds",
        sku="AUD-EB-01",
        unit_cost=Decimal("45.0000"),
        selling_price=Decimal("99.0000"),
        reorder_point=Decimal("20.000"),
        target_stock_quantity=Decimal("100.000"),
    )
    session.add_all([prod_a, prod_b])
    session.flush()

    return {
        "biz_a": biz_a,
        "biz_b": biz_b,
        "user": user,
        "cat_a": cat_a,
        "cat_b": cat_b,
        "loc_a": loc_a,
        "loc_b": loc_b,
        "sup_a": sup_a,
        "sup_b": sup_b,
        "prod_a": prod_a,
        "prod_b": prod_b,
    }


def test_all_expected_tables_registered() -> None:
    expected = {
        "businesses",
        "users",
        "business_memberships",
        "product_categories",
        "products",
        "inventory_locations",
        "inventory_stock",
        "inventory_movements",
        "suppliers",
        "supplier_products",
        "purchase_orders",
        "purchase_order_items",
        "approval_requests",
        "approval_decisions",
        "customers",
        "invoices",
        "invoice_payments",
        "workflows",
        "workflow_events",
        "audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_supplier_and_supplier_product_creation(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    offer = SupplierProduct(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        product_id=data["prod_a"].id,
        supplier_sku="GWE-USBC-2M",
        unit_price=Decimal("11.7500"),
        minimum_order_quantity=Decimal("25.000"),
        pack_size=Decimal("5.000"),
        lead_time_days=4,
        availability_status="AVAILABLE",
    )
    db_session.add(offer)
    db_session.commit()
    assert offer.id is not None
    assert offer.price_effective_at is not None


def test_cross_business_supplier_product_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    cross_offer = SupplierProduct(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_b"].id,  # Belongs to biz_b!
        product_id=data["prod_a"].id,
        unit_price=Decimal("10.0000"),
        minimum_order_quantity=Decimal("10.000"),
        pack_size=Decimal("1.000"),
        lead_time_days=3,
    )
    db_session.add(cross_offer)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_product_category_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_product = Product(
        business_id=data["biz_a"].id,
        category_id=data["cat_b"].id,  # Belongs to biz_b!
        name="Cross-Tenant Adapter",
        sku="BAD-SKU-1",
    )
    db_session.add(bad_product)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_inventory_stock_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_stock = InventoryStock(
        business_id=data["biz_a"].id,
        product_id=data["prod_a"].id,
        location_id=data["loc_b"].id,  # Belongs to biz_b!
        quantity_on_hand=Decimal("10.000"),
    )
    db_session.add(bad_stock)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_inventory_movement_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_movement = InventoryMovement(
        business_id=data["biz_a"].id,
        product_id=data["prod_b"].id,  # Belongs to biz_b!
        location_id=data["loc_a"].id,
        movement_type="STOCK_RECEIVED",
        quantity_change=Decimal("5.000"),
        performed_by=data["user"].id,
    )
    db_session.add(bad_movement)
    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"unit_price": Decimal("-1.0000")},
        {"minimum_order_quantity": Decimal("0.000")},
        {"pack_size": Decimal("0.000")},
        {"lead_time_days": -1},
        {"availability_status": "UNKNOWN"},
    ],
)
def test_supplier_product_check_constraints(db_session: Session, kwargs: dict) -> None:
    data = _seed_two_businesses(db_session)
    defaults = {
        "business_id": data["biz_a"].id,
        "supplier_id": data["sup_a"].id,
        "product_id": data["prod_a"].id,
        "unit_price": Decimal("10.0000"),
        "minimum_order_quantity": Decimal("1.000"),
        "pack_size": Decimal("1.000"),
        "lead_time_days": 2,
        "availability_status": "AVAILABLE",
    }
    defaults.update(kwargs)
    db_session.add(SupplierProduct(**defaults))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_membership_role_check_constraint(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_membership = BusinessMembership(
        business_id=data["biz_a"].id,
        user_id=data["user"].id,
        role="SUPERADMIN",
    )
    db_session.add(bad_membership)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_product_target_stock_gte_reorder_point(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_product = Product(
        business_id=data["biz_a"].id,
        name="Invalid Threshold Item",
        sku="BAD-THRESH-1",
        reorder_point=Decimal("50.000"),
        target_stock_quantity=Decimal("20.000"),
    )
    db_session.add(bad_product)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_purchase_order_and_approval_flow(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-2026-0001",
        status="PENDING_APPROVAL",
        version=1,
        currency_code="AED",
        subtotal=Decimal("587.5000"),
        tax_amount=Decimal("29.3750"),
        total_amount=Decimal("616.8750"),
        idempotency_key="idem-po-0001",
        created_by=data["user"].id,
    )
    db_session.add(po)
    db_session.flush()

    item = PurchaseOrderItem(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        product_id=data["prod_a"].id,
        product_sku_snapshot=data["prod_a"].sku,
        product_name_snapshot=data["prod_a"].name,
        quantity=Decimal("50.000"),
        unit_price=Decimal("11.7500"),
        tax_rate=Decimal("0.0500"),
        line_subtotal=Decimal("587.5000"),
        line_tax=Decimal("29.3750"),
        line_total=Decimal("616.8750"),
    )
    req = ApprovalRequest(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        purchase_order_version=1,
        content_hash="sha256:abc123",
        requested_by=data["user"].id,
        status="APPROVED",
    )
    db_session.add_all([item, req])
    db_session.flush()

    decision = ApprovalDecision(
        business_id=data["biz_a"].id,
        approval_request_id=req.id,
        decided_by=data["user"].id,
        decision="APPROVED",
        comments="Within monthly AED 10,000 budget.",
    )
    db_session.add(decision)
    db_session.commit()
    assert decision.id is not None


def test_cross_business_purchase_order_supplier_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_b"].id,  # Belongs to biz_b!
        po_number="PO-CROSS-1",
        created_by=data["user"].id,
    )
    db_session.add(po)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_po_item_product_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-2026-0002",
        created_by=data["user"].id,
    )
    db_session.add(po)
    db_session.flush()

    item = PurchaseOrderItem(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        product_id=data["prod_b"].id,  # Belongs to biz_b!
        product_sku_snapshot="AUD-EB-01",
        product_name_snapshot="Wireless Earbuds",
        quantity=Decimal("10.000"),
        unit_price=Decimal("45.0000"),
        line_subtotal=Decimal("450.0000"),
        line_tax=Decimal("0.0000"),
        line_total=Decimal("450.0000"),
    )
    db_session.add(item)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_approval_request_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po_b = PurchaseOrder(
        business_id=data["biz_b"].id,
        supplier_id=data["sup_b"].id,
        po_number="PO-B-0001",
        created_by=data["user"].id,
    )
    db_session.add(po_b)
    db_session.flush()

    req = ApprovalRequest(
        business_id=data["biz_a"].id,  # Different business from po_b!
        purchase_order_id=po_b.id,
        purchase_order_version=1,
        content_hash="sha256:xyz",
        requested_by=data["user"].id,
    )
    db_session.add(req)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_purchase_order_idempotency_key_unique_but_nullable(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    # Multiple NULL idempotency keys are allowed
    po1 = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-NULL-1",
        idempotency_key=None,
        created_by=data["user"].id,
    )
    po2 = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-NULL-2",
        idempotency_key=None,
        created_by=data["user"].id,
    )
    db_session.add_all([po1, po2])
    db_session.flush()

    # Duplicate non-null idempotency key within the same business is rejected
    po3 = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-DUP-1",
        idempotency_key="same-key",
        created_by=data["user"].id,
    )
    po4 = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-DUP-2",
        idempotency_key="same-key",
        created_by=data["user"].id,
    )
    db_session.add_all([po3, po4])
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_approval_decision_single_decision_per_request(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-2026-0003",
        created_by=data["user"].id,
    )
    db_session.add(po)
    db_session.flush()

    req = ApprovalRequest(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        purchase_order_version=1,
        content_hash="sha256:hash1",
        requested_by=data["user"].id,
    )
    db_session.add(req)
    db_session.flush()

    d1 = ApprovalDecision(
        business_id=data["biz_a"].id,
        approval_request_id=req.id,
        decided_by=data["user"].id,
        decision="APPROVED",
    )
    d2 = ApprovalDecision(
        business_id=data["biz_a"].id,
        approval_request_id=req.id,
        decided_by=data["user"].id,
        decision="REJECTED",
    )
    db_session.add(d1)
    db_session.flush()
    db_session.add(d2)
    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "INVALID_STATUS"},
        {"version": 0},
        {"subtotal": Decimal("-1.0000")},
        {"tax_amount": Decimal("-0.0100")},
        {"total_amount": Decimal("-1.0000")},
    ],
)
def test_purchase_order_check_constraints(db_session: Session, kwargs: dict) -> None:
    data = _seed_two_businesses(db_session)
    defaults = {
        "business_id": data["biz_a"].id,
        "supplier_id": data["sup_a"].id,
        "po_number": "PO-CHK-1",
        "created_by": data["user"].id,
    }
    defaults.update(kwargs)
    db_session.add(PurchaseOrder(**defaults))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_po_item_quantity_must_be_positive(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-CHK-2",
        created_by=data["user"].id,
    )
    db_session.add(po)
    db_session.flush()

    bad_item = PurchaseOrderItem(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        product_id=data["prod_a"].id,
        product_sku_snapshot="ACC-USBC-2M",
        product_name_snapshot="USB-C Braided Cable 2m",
        quantity=Decimal("0.000"),
        unit_price=Decimal("10.0000"),
        line_subtotal=Decimal("0.0000"),
        line_tax=Decimal("0.0000"),
        line_total=Decimal("0.0000"),
    )
    db_session.add(bad_item)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_approval_decision_invalid_value_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    po = PurchaseOrder(
        business_id=data["biz_a"].id,
        supplier_id=data["sup_a"].id,
        po_number="PO-CHK-3",
        created_by=data["user"].id,
    )
    db_session.add(po)
    db_session.flush()

    req = ApprovalRequest(
        business_id=data["biz_a"].id,
        purchase_order_id=po.id,
        purchase_order_version=1,
        content_hash="sha256:hash2",
        requested_by=data["user"].id,
    )
    db_session.add(req)
    db_session.flush()

    bad_decision = ApprovalDecision(
        business_id=data["biz_a"].id,
        approval_request_id=req.id,
        decided_by=data["user"].id,
        decision="MAYBE",
    )
    db_session.add(bad_decision)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_customer_invoice_and_payment_flow(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    customer = Customer(
        business_id=data["biz_a"].id,
        customer_code="CUST-001",
        name="Al Noor Electronics Retail",
        email="ap@alnoor.ae",
    )
    db_session.add(customer)
    db_session.flush()

    invoice = Invoice(
        business_id=data["biz_a"].id,
        customer_id=customer.id,
        invoice_number="INV-2026-0001",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        currency_code="AED",
        total_amount=Decimal("2500.0000"),
        status="PARTIALLY_PAID",
    )
    db_session.add(invoice)
    db_session.flush()

    payment = InvoicePayment(
        business_id=data["biz_a"].id,
        invoice_id=invoice.id,
        amount=Decimal("1000.0000"),
        payment_date=date(2026, 12, 15),
        reference="BANK-TXN-991",
        recorded_by=data["user"].id,
    )
    db_session.add(payment)
    db_session.commit()
    assert payment.id is not None


def test_cross_business_invoice_customer_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    cust_b = Customer(
        business_id=data["biz_b"].id,
        customer_code="CUST-B-1",
        name="Other Business Customer",
    )
    db_session.add(cust_b)
    db_session.flush()

    bad_invoice = Invoice(
        business_id=data["biz_a"].id,
        customer_id=cust_b.id,  # Belongs to biz_b!
        invoice_number="INV-CROSS-1",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 15),
        total_amount=Decimal("500.0000"),
    )
    db_session.add(bad_invoice)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_invoice_payment_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    cust_b = Customer(
        business_id=data["biz_b"].id,
        customer_code="CUST-B-2",
        name="Other Business Customer 2",
    )
    db_session.add(cust_b)
    db_session.flush()

    inv_b = Invoice(
        business_id=data["biz_b"].id,
        customer_id=cust_b.id,
        invoice_number="INV-B-0001",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 15),
        total_amount=Decimal("500.0000"),
    )
    db_session.add(inv_b)
    db_session.flush()

    bad_payment = InvoicePayment(
        business_id=data["biz_a"].id,  # Different business from inv_b!
        invoice_id=inv_b.id,
        amount=Decimal("100.0000"),
        payment_date=date(2026, 12, 10),
    )
    db_session.add(bad_payment)
    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"total_amount": Decimal("-1.0000")},
        {"due_date": date(2026, 11, 30)},  # Earlier than invoice_date 2026-12-01
        {"status": "OVERDUE"},  # Derived in logic, not stored status
    ],
)
def test_invoice_check_constraints(db_session: Session, kwargs: dict) -> None:
    data = _seed_two_businesses(db_session)
    cust = Customer(
        business_id=data["biz_a"].id,
        customer_code="CUST-CHK-1",
        name="Check Customer",
    )
    db_session.add(cust)
    db_session.flush()

    defaults = {
        "business_id": data["biz_a"].id,
        "customer_id": cust.id,
        "invoice_number": "INV-CHK-1",
        "invoice_date": date(2026, 12, 1),
        "due_date": date(2026, 12, 31),
        "total_amount": Decimal("100.0000"),
        "status": "ISSUED",
    }
    defaults.update(kwargs)
    db_session.add(Invoice(**defaults))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_invoice_payment_amount_must_be_positive(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    cust = Customer(
        business_id=data["biz_a"].id,
        customer_code="CUST-CHK-2",
        name="Check Customer 2",
    )
    db_session.add(cust)
    db_session.flush()

    inv = Invoice(
        business_id=data["biz_a"].id,
        customer_id=cust.id,
        invoice_number="INV-CHK-2",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        total_amount=Decimal("100.0000"),
    )
    db_session.add(inv)
    db_session.flush()

    bad_payment = InvoicePayment(
        business_id=data["biz_a"].id,
        invoice_id=inv.id,
        amount=Decimal("0.0000"),
        payment_date=date(2026, 12, 10),
    )
    db_session.add(bad_payment)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_workflow_event_and_audit_log_flow(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    wf = Workflow(
        business_id=data["biz_a"].id,
        user_id=data["user"].id,
        workflow_type="REORDER_RECOMMENDATION",
        status="WAITING_FOR_APPROVAL",
        user_request="Recommend reorders within AED 10,000 budget.",
        current_step="request_approval",
        thread_id="thread-abc-123",
    )
    db_session.add(wf)
    db_session.flush()

    evt = WorkflowEvent(
        business_id=data["biz_a"].id,
        workflow_id=wf.id,
        event_type="APPROVAL_REQUESTED",
        step_name="request_approval",
        details={"budget_aed": "10000.00", "draft_count": 2},
    )
    audit = AuditLog(
        business_id=data["biz_a"].id,
        actor_user_id=data["user"].id,
        actor_type="AGENT",
        action="PURCHASE_ORDER_CREATED",
        entity_type="purchase_order",
        entity_id=wf.id,
        previous_state=None,
        new_state={"status": "PENDING_APPROVAL", "version": 1},
        workflow_id=wf.id,
    )
    db_session.add_all([evt, audit])
    db_session.commit()
    assert evt.id is not None
    assert audit.id is not None


def test_cross_business_workflow_event_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    wf_b = Workflow(
        business_id=data["biz_b"].id,
        user_id=data["user"].id,
        workflow_type="REORDER_RECOMMENDATION",
        status="RUNNING",
        user_request="Check stock",
    )
    db_session.add(wf_b)
    db_session.flush()

    bad_evt = WorkflowEvent(
        business_id=data["biz_a"].id,
        workflow_id=wf_b.id,  # Belongs to biz_b!
        event_type="WORKFLOW_STARTED",
    )
    db_session.add(bad_evt)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_cross_business_audit_log_workflow_rejected(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    wf_b = Workflow(
        business_id=data["biz_b"].id,
        user_id=data["user"].id,
        workflow_type="REORDER_RECOMMENDATION",
        status="RUNNING",
        user_request="Check stock",
    )
    db_session.add(wf_b)
    db_session.flush()

    bad_audit = AuditLog(
        business_id=data["biz_a"].id,
        actor_type="AGENT",
        action="PURCHASE_ORDER_CREATED",
        entity_type="purchase_order",
        entity_id=wf_b.id,
        workflow_id=wf_b.id,  # Belongs to biz_b!
    )
    db_session.add(bad_audit)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_workflow_and_audit_check_constraints(db_session: Session) -> None:
    data = _seed_two_businesses(db_session)
    bad_wf = Workflow(
        business_id=data["biz_a"].id,
        user_id=data["user"].id,
        workflow_type="REORDER_RECOMMENDATION",
        status="PAUSED_FOREVER",
        user_request="Check stock",
    )
    db_session.add(bad_wf)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    bad_audit = AuditLog(
        business_id=data["biz_a"].id,
        actor_type="EXTERNAL_BOT",
        action="SOMETHING",
        entity_type="product",
        entity_id=data["prod_a"].id,
    )
    db_session.add(bad_audit)
    with pytest.raises(IntegrityError):
        db_session.flush()
