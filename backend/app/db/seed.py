from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    Business,
    BusinessMembership,
    Customer,
    InventoryLocation,
    InventoryMovement,
    Invoice,
    InvoicePayment,
    Product,
    ProductCategory,
    Supplier,
    SupplierProduct,
    User,
)
from app.services.inventory_service import record_stock_movement

DEMO_BUSINESS_NAME = "Gulf Spark Electronics LLC"
DEMO_USER_PASSWORD = "DemoPass123!"


def _ensure_demo_sales_velocity(db: Session, business_id: uuid.UUID) -> None:
    """Idempotently seed 30-day STOCK_SOLD history if none exists yet."""
    existing_sales = db.scalar(
        select(func.count(InventoryMovement.id)).where(
            InventoryMovement.business_id == business_id,
            InventoryMovement.movement_type == "STOCK_SOLD",
        )
    )
    if existing_sales and existing_sales > 0:
        return

    location = db.scalar(
        select(InventoryLocation).where(InventoryLocation.business_id == business_id)
    )
    owner = db.scalar(select(User).where(User.email == "owner@gulfspark.ae"))
    if location is None:
        return

    # Receive extra buffer then record historical sales so ending balances remain identical
    # while establishing realistic 30-day daily sales velocity.
    sales_specs = [
        ("GS-USBC-2M", Decimal("300.000")),  # 10/day -> 2.0 days left vs 6d lead time
        ("GS-PB-10K", Decimal("90.000")),    # 3/day  -> 4.0 days left vs 7d lead time
        ("GS-HDMI-3M", Decimal("180.000")),  # 6/day  -> 5.0 days left vs 2d lead time
        ("GS-ANC-01", Decimal("60.000")),    # 2/day  -> 5.0 days left vs 3d lead time
        ("GS-WALL-20W", Decimal("150.000")), # 5/day  -> 24.0 days left vs 2d lead time (healthy)
        ("GS-CASE-16P", Decimal("60.000")),  # 2/day  -> 90.0 days left (healthy)
    ]
    now = datetime.now(timezone.utc)
    for idx, (sku, total_sold) in enumerate(sales_specs, start=1):
        product = db.scalar(
            select(Product).where(Product.business_id == business_id, Product.sku == sku)
        )
        if product is None:
            continue
        record_stock_movement(
            db,
            business_id=business_id,
            product_id=product.id,
            location_id=location.id,
            movement_type="STOCK_RECEIVED",
            quantity_change=total_sold,
            performed_by=owner.id if owner else None,
            notes="Historical restock prior to 30-day sales window",
            created_at=now - timedelta(days=31),
        )
        record_stock_movement(
            db,
            business_id=business_id,
            product_id=product.id,
            location_id=location.id,
            movement_type="STOCK_SOLD",
            quantity_change=-total_sold,
            performed_by=owner.id if owner else None,
            notes="30-day synthetic retail distribution sales",
            created_at=now - timedelta(days=idx),
        )


def seed_demo_business(db: Session) -> uuid.UUID:
    """Idempotently seed a synthetic UAE electronics accessories distributor."""
    existing = db.scalar(select(Business).where(Business.name == DEMO_BUSINESS_NAME))
    if existing is not None:
        _ensure_demo_sales_velocity(db, existing.id)
        return existing.id

    business = Business(
        name=DEMO_BUSINESS_NAME,
        industry="Electronics Accessories Distribution",
        email="ops@gulfspark.ae",
        phone="+971-4-555-0190",
        currency_code="AED",
        timezone="Asia/Dubai",
        purchasing_budget=Decimal("10000.0000"),
    )
    db.add(business)
    db.flush()

    demo_hash = hash_password(DEMO_USER_PASSWORD)
    owner = User(
        email="owner@gulfspark.ae",
        full_name="Tariq Al Mansoori",
        hashed_password=demo_hash,
    )
    manager = User(
        email="manager@gulfspark.ae",
        full_name="Nadia Hassan",
        hashed_password=demo_hash,
    )
    staff = User(
        email="staff@gulfspark.ae",
        full_name="Rami Khoury",
        hashed_password=demo_hash,
    )
    db.add_all([owner, manager, staff])
    db.flush()

    db.add_all(
        [
            BusinessMembership(business_id=business.id, user_id=owner.id, role="OWNER"),
            BusinessMembership(business_id=business.id, user_id=manager.id, role="MANAGER"),
            BusinessMembership(business_id=business.id, user_id=staff.id, role="STAFF"),
        ]
    )

    cat_cables = ProductCategory(business_id=business.id, name="Cables & Adapters")
    cat_power = ProductCategory(business_id=business.id, name="Power & Charging")
    cat_audio = ProductCategory(business_id=business.id, name="Audio Accessories")
    cat_cases = ProductCategory(business_id=business.id, name="Protective Cases")
    db.add_all([cat_cables, cat_power, cat_audio, cat_cases])

    warehouse = InventoryLocation(
        business_id=business.id,
        name="Dubai Al Quoz Warehouse",
        address="Al Quoz Industrial Area 3, Dubai, UAE",
    )
    db.add(warehouse)

    sup_fast = Supplier(
        business_id=business.id,
        name="Emirates Express Tech Supply",
        email="orders@emiratesexpress.ae",
        phone="+971-4-555-0111",
    )
    sup_value = Supplier(
        business_id=business.id,
        name="Shenzhen Direct Gulf Hub",
        email="sales@szgulfhub.ae",
        phone="+971-4-555-0122",
    )
    sup_audio = Supplier(
        business_id=business.id,
        name="Deira Wholesale Audio",
        email="wholesale@deiraaudio.ae",
        phone="+971-4-555-0133",
    )
    sup_inactive = Supplier(
        business_id=business.id,
        name="Legacy Discontinued Imports",
        is_active=False,
    )
    db.add_all([sup_fast, sup_value, sup_audio, sup_inactive])
    db.flush()

    products_spec = [
        # Zero-stock urgent item (two competing active suppliers)
        (
            "GS-GAN-65W",
            "USB-C 65W GaN Fast Charger",
            cat_power.id,
            sup_fast.id,
            Decimal("48.0000"),
            Decimal("119.0000"),
            Decimal("40.000"),
            Decimal("120.000"),
            Decimal("0.000"),
            Decimal("0.000"),
        ),
        # Low-stock items below reorder point
        (
            "GS-USBC-2M",
            "USB-C Braided Cable 2m",
            cat_cables.id,
            sup_value.id,
            Decimal("11.0000"),
            Decimal("29.0000"),
            Decimal("80.000"),
            Decimal("250.000"),
            Decimal("25.000"),
            Decimal("5.000"),
        ),
        (
            "GS-PB-10K",
            "MagSafe Power Bank 10000mAh",
            cat_power.id,
            sup_value.id,
            Decimal("62.0000"),
            Decimal("149.0000"),
            Decimal("30.000"),
            Decimal("80.000"),
            Decimal("12.000"),
            Decimal("0.000"),
        ),
        (
            "GS-HDMI-3M",
            "HDMI 2.1 Ultra Cable 3m",
            cat_cables.id,
            sup_fast.id,
            Decimal("18.5000"),
            Decimal("45.0000"),
            Decimal("50.000"),
            Decimal("150.000"),
            Decimal("30.000"),
            Decimal("0.000"),
        ),
        (
            "GS-ANC-01",
            "Bluetooth ANC Wireless Earbuds",
            cat_audio.id,
            sup_audio.id,
            Decimal("78.0000"),
            Decimal("179.0000"),
            Decimal("25.000"),
            Decimal("65.000"),
            Decimal("15.000"),
            Decimal("5.000"),
        ),
        # Low stock with NO eligible supplier offer
        (
            "GS-TB4-DOCK",
            "Thunderbolt 4 Dock Pro",
            cat_cables.id,
            None,
            Decimal("320.0000"),
            Decimal("699.0000"),
            Decimal("10.000"),
            Decimal("25.000"),
            Decimal("2.000"),
            Decimal("0.000"),
        ),
        # Healthy stock items above reorder point
        (
            "GS-WALL-20W",
            "20W USB-C Wall Adapter",
            cat_power.id,
            sup_fast.id,
            Decimal("20.0000"),
            Decimal("49.0000"),
            Decimal("50.000"),
            Decimal("150.000"),
            Decimal("130.000"),
            Decimal("10.000"),
        ),
        (
            "GS-CASE-16P",
            "Silicone MagSafe Case",
            cat_cases.id,
            sup_value.id,
            Decimal("9.5000"),
            Decimal("35.0000"),
            Decimal("60.000"),
            Decimal("200.000"),
            Decimal("180.000"),
            Decimal("0.000"),
        ),
    ]

    products_by_sku: dict[str, Product] = {}
    for (
        sku,
        name,
        cat_id,
        pref_sup_id,
        unit_cost,
        selling_price,
        reorder_pt,
        target_qty,
        on_hand,
        reserved,
    ) in products_spec:
        product = Product(
            business_id=business.id,
            category_id=cat_id,
            preferred_supplier_id=pref_sup_id,
            sku=sku,
            name=name,
            unit="unit",
            unit_cost=unit_cost,
            selling_price=selling_price,
            reorder_point=reorder_pt,
            target_stock_quantity=target_qty,
        )
        db.add(product)
        db.flush()
        products_by_sku[sku] = product

        if on_hand > 0:
            record_stock_movement(
                db,
                business_id=business.id,
                product_id=product.id,
                location_id=warehouse.id,
                movement_type="STOCK_RECEIVED",
                quantity_change=on_hand,
                performed_by=owner.id,
                notes="Initial synthetic opening stock",
            )
        if reserved > 0:
            record_stock_movement(
                db,
                business_id=business.id,
                product_id=product.id,
                location_id=warehouse.id,
                movement_type="STOCK_RESERVED",
                quantity_change=reserved,
                performed_by=staff.id,
                notes="Reserved for pending retail order",
            )

    db.add_all(
        [
            # GS-GAN-65W: fast 2-day vs cheaper 7-day
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_fast.id,
                product_id=products_by_sku["GS-GAN-65W"].id,
                supplier_sku="EET-GAN65",
                unit_price=Decimal("49.0000"),
                minimum_order_quantity=Decimal("20.000"),
                pack_size=Decimal("10.000"),
                lead_time_days=2,
                availability_status="AVAILABLE",
            ),
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_value.id,
                product_id=products_by_sku["GS-GAN-65W"].id,
                supplier_sku="SZG-GAN65",
                unit_price=Decimal("44.0000"),
                minimum_order_quantity=Decimal("50.000"),
                pack_size=Decimal("25.000"),
                lead_time_days=8,
                availability_status="AVAILABLE",
            ),
            # GS-USBC-2M
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_value.id,
                product_id=products_by_sku["GS-USBC-2M"].id,
                supplier_sku="SZG-CBL2M",
                unit_price=Decimal("10.2500"),
                minimum_order_quantity=Decimal("50.000"),
                pack_size=Decimal("25.000"),
                lead_time_days=6,
                availability_status="AVAILABLE",
            ),
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_fast.id,
                product_id=products_by_sku["GS-USBC-2M"].id,
                supplier_sku="EET-CBL2M",
                unit_price=Decimal("12.0000"),
                minimum_order_quantity=Decimal("20.000"),
                pack_size=Decimal("10.000"),
                lead_time_days=2,
                availability_status="LIMITED",
            ),
            # GS-PB-10K
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_value.id,
                product_id=products_by_sku["GS-PB-10K"].id,
                supplier_sku="SZG-PB10K",
                unit_price=Decimal("59.5000"),
                minimum_order_quantity=Decimal("20.000"),
                pack_size=Decimal("10.000"),
                lead_time_days=7,
                availability_status="AVAILABLE",
            ),
            # GS-HDMI-3M
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_fast.id,
                product_id=products_by_sku["GS-HDMI-3M"].id,
                supplier_sku="EET-HDMI3M",
                unit_price=Decimal("18.0000"),
                minimum_order_quantity=Decimal("25.000"),
                pack_size=Decimal("5.000"),
                lead_time_days=2,
                availability_status="AVAILABLE",
            ),
            # GS-ANC-01
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_audio.id,
                product_id=products_by_sku["GS-ANC-01"].id,
                supplier_sku="DWA-ANC01",
                unit_price=Decimal("74.0000"),
                minimum_order_quantity=Decimal("10.000"),
                pack_size=Decimal("5.000"),
                lead_time_days=3,
                availability_status="AVAILABLE",
            ),
            # GS-TB4-DOCK: only unavailable / inactive offers
            SupplierProduct(
                business_id=business.id,
                supplier_id=sup_inactive.id,
                product_id=products_by_sku["GS-TB4-DOCK"].id,
                supplier_sku="OLD-TB4",
                unit_price=Decimal("310.0000"),
                minimum_order_quantity=Decimal("5.000"),
                pack_size=Decimal("1.000"),
                lead_time_days=14,
                availability_status="DISCONTINUED",
            ),
        ]
    )

    # Customers and invoices (paid, partial overdue, issued overdue, current, cancelled)
    cust_1 = Customer(
        business_id=business.id,
        customer_code="RET-001",
        name="BurJuman Mobile Corner",
        email="accounts@burjumanmobile.ae",
    )
    cust_2 = Customer(
        business_id=business.id,
        customer_code="RET-002",
        name="Sharjah Mega Gadgets",
        email="finance@sharjahgadgets.ae",
    )
    db.add_all([cust_1, cust_2])
    db.flush()

    today = date.today()
    inv_overdue = Invoice(
        business_id=business.id,
        customer_id=cust_1.id,
        invoice_number="INV-2026-0101",
        invoice_date=today - timedelta(days=45),
        due_date=today - timedelta(days=15),
        currency_code="AED",
        total_amount=Decimal("4200.0000"),
        status="PARTIALLY_PAID",
    )
    inv_issued_overdue = Invoice(
        business_id=business.id,
        customer_id=cust_2.id,
        invoice_number="INV-2026-0102",
        invoice_date=today - timedelta(days=35),
        due_date=today - timedelta(days=5),
        currency_code="AED",
        total_amount=Decimal("1850.0000"),
        status="ISSUED",
    )
    inv_paid = Invoice(
        business_id=business.id,
        customer_id=cust_1.id,
        invoice_number="INV-2026-0103",
        invoice_date=today - timedelta(days=20),
        due_date=today + timedelta(days=10),
        currency_code="AED",
        total_amount=Decimal("3100.0000"),
        status="PAID",
    )
    inv_cancelled = Invoice(
        business_id=business.id,
        customer_id=cust_2.id,
        invoice_number="INV-2026-0104",
        invoice_date=today - timedelta(days=10),
        due_date=today + timedelta(days=20),
        currency_code="AED",
        total_amount=Decimal("900.0000"),
        status="CANCELLED",
    )
    db.add_all([inv_overdue, inv_issued_overdue, inv_paid, inv_cancelled])
    db.flush()

    db.add_all(
        [
            InvoicePayment(
                business_id=business.id,
                invoice_id=inv_overdue.id,
                amount=Decimal("1500.0000"),
                payment_date=today - timedelta(days=20),
                reference="WT-AED-101",
                recorded_by=manager.id,
            ),
            InvoicePayment(
                business_id=business.id,
                invoice_id=inv_paid.id,
                amount=Decimal("3100.0000"),
                payment_date=today - timedelta(days=12),
                reference="WT-AED-103",
                recorded_by=manager.id,
            ),
        ]
    )
    db.flush()
    _ensure_demo_sales_velocity(db, business.id)
    return business.id


def main() -> None:
    with SessionLocal() as db:
        business_id = seed_demo_business(db)
        db.commit()
        print(f"Seeded demo business '{DEMO_BUSINESS_NAME}' (id={business_id}).")


if __name__ == "__main__":
    main()
