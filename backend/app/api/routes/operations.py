from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext, get_business_context
from app.db.session import get_db
from app.models import (
    ApprovalRequest,
    AuditLog,
    Customer,
    InventoryLocation,
    Invoice,
    Product,
    ProductCategory,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierProduct,
    Workflow,
    WorkflowEvent,
)
from app.schemas.operations import (
    ApprovalDecisionOut,
    ApprovalDecisionRequest,
    ApprovalRequestOut,
    AuditLogOut,
    BudgetRecommendationPlanOut,
    CreateCategoryRequest,
    CreateCustomerRequest,
    CreateInvoiceRequest,
    CreateProductRequest,
    CreatePurchaseOrderRequest,
    CreateSupplierRequest,
    CustomerOut,
    ExecutePurchaseOrderRequest,
    InventoryProductOut,
    InvoiceSummaryOut,
    LowStockItemOut,
    OverviewOut,
    PendingApprovalDetailOut,
    PendingApprovalItemOut,
    ProductCategoryOut,
    PurchaseOrderDetailOut,
    PurchaseOrderOut,
    PurchaseOrderWithItemsOut,
    QuickDraftPORequest,
    QuickDraftPOResponse,
    RecordInvoicePaymentRequest,
    ReorderRecommendationRequest,
    StockMovementRequest,
    StockMovementResponse,
    SupplierOfferOut,
    SupplierSummaryOut,
    UpdateProductRequest,
    UpdatePurchaseOrderRequest,
    UpsertSupplierOfferRequest,
    WorkflowSummaryOut,
)
from app.services import (
    BusinessRuleError,
    NotFoundError,
    PurchaseOrderLineInput,
    compare_suppliers_for_product,
    create_purchase_order_draft,
    decide_approval,
    execute_approved_purchase_order,
    get_inventory_product_positions,
    get_invoice_summary,
    get_low_stock_products,
    list_invoices,
    list_overdue_invoices,
    plan_quick_draft_po_for_product,
    recommend_reorders_within_budget,
    record_invoice_payment,
    record_stock_movement,
    submit_po_for_approval,
    update_purchase_order_items,
)

router = APIRouter(prefix="/api/v1/businesses/{business_id}", tags=["operations"])


@router.get("/overview", response_model=OverviewOut)
def get_overview(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> OverviewOut:
    low_stock = get_low_stock_products(db, ctx.business.id)
    overdue = list_overdue_invoices(db, ctx.business.id)
    total_products = (
        db.scalar(
            select(func.count(Product.id)).where(
                Product.business_id == ctx.business.id, Product.is_active.is_(True)
            )
        )
        or 0
    )
    active_suppliers = (
        db.scalar(
            select(func.count(Supplier.id)).where(
                Supplier.business_id == ctx.business.id, Supplier.is_active.is_(True)
            )
        )
        or 0
    )
    pending_approvals = (
        db.scalar(
            select(func.count(ApprovalRequest.id)).where(
                ApprovalRequest.business_id == ctx.business.id,
                ApprovalRequest.status == "PENDING",
            )
        )
        or 0
    )
    default_loc = db.scalar(
        select(InventoryLocation.id).where(
            InventoryLocation.business_id == ctx.business.id,
            InventoryLocation.is_active.is_(True),
        )
    )
    overdue_total = sum((inv.outstanding_balance for inv in overdue), Decimal("0"))
    return OverviewOut(
        business_id=ctx.business.id,
        business_name=ctx.business.name,
        currency_code=ctx.business.currency_code,
        purchasing_budget=ctx.business.purchasing_budget,
        total_products=total_products,
        low_stock_count=len(low_stock),
        out_of_stock_count=sum(1 for item in low_stock if item.is_out_of_stock),
        active_suppliers_count=active_suppliers,
        pending_approvals_count=pending_approvals,
        overdue_invoices_count=len(overdue),
        overdue_balance_total=overdue_total,
        default_location_id=default_loc,
    )


@router.get("/categories", response_model=list[ProductCategoryOut])
def get_categories(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[ProductCategoryOut]:
    rows = db.scalars(
        select(ProductCategory)
        .where(ProductCategory.business_id == ctx.business.id)
        .order_by(ProductCategory.name.asc())
    ).all()
    return [ProductCategoryOut.model_validate(row) for row in rows]


@router.post("/categories", response_model=ProductCategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CreateCategoryRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> ProductCategoryOut:
    existing = db.scalar(
        select(ProductCategory).where(
            ProductCategory.business_id == ctx.business.id,
            ProductCategory.name == payload.name,
        )
    )
    if existing is not None:
        raise BusinessRuleError(f"Category '{payload.name}' already exists.")
    cat = ProductCategory(
        business_id=ctx.business.id,
        name=payload.name,
        description=payload.description,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return ProductCategoryOut.model_validate(cat)


@router.get("/inventory/products", response_model=list[InventoryProductOut])
def get_inventory_products(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[InventoryProductOut]:
    positions = get_inventory_product_positions(db, ctx.business.id)
    return [
        InventoryProductOut(
            product_id=p.product_id,
            sku=p.sku,
            name=p.name,
            category_name=p.category_name,
            unit=p.unit,
            unit_cost=p.unit_cost,
            selling_price=p.selling_price,
            on_hand_quantity=p.on_hand_quantity,
            reserved_quantity=p.reserved_quantity,
            available_quantity=p.available_quantity,
            reorder_point=p.reorder_point,
            target_stock_quantity=p.target_stock_quantity,
            is_low_stock=p.is_low_stock,
            is_out_of_stock=p.is_out_of_stock,
            avg_daily_sales=p.avg_daily_sales,
            days_of_stock_left=p.days_of_stock_left,
            min_lead_time_days=p.min_lead_time_days,
            demand_risk=p.demand_risk,
        )
        for p in positions
    ]


@router.post("/products", response_model=InventoryProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: CreateProductRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> InventoryProductOut:
    if payload.target_stock_quantity < payload.reorder_point:
        raise BusinessRuleError("target_stock_quantity must be >= reorder_point.")

    existing = db.scalar(
        select(Product).where(
            Product.business_id == ctx.business.id,
            Product.sku == payload.sku,
        )
    )
    if existing is not None:
        raise BusinessRuleError(f"SKU '{payload.sku}' already exists.")

    if payload.category_id is not None:
        cat = db.scalar(
            select(ProductCategory).where(
                ProductCategory.id == payload.category_id,
                ProductCategory.business_id == ctx.business.id,
            )
        )
        if cat is None:
            raise NotFoundError("ProductCategory not found for this business.")

    product = Product(
        business_id=ctx.business.id,
        category_id=payload.category_id,
        sku=payload.sku,
        name=payload.name,
        unit=payload.unit,
        unit_cost=payload.unit_cost,
        selling_price=payload.selling_price,
        reorder_point=payload.reorder_point,
        target_stock_quantity=payload.target_stock_quantity,
    )
    db.add(product)
    db.flush()

    if payload.initial_stock > 0:
        location_id = payload.location_id or db.scalar(
            select(InventoryLocation.id).where(
                InventoryLocation.business_id == ctx.business.id,
                InventoryLocation.is_active.is_(True),
            )
        )
        if location_id is None:
            raise BusinessRuleError("No active inventory location found for initial stock.")
        record_stock_movement(
            db,
            business_id=ctx.business.id,
            product_id=product.id,
            location_id=location_id,
            movement_type="STOCK_RECEIVED",
            quantity_change=payload.initial_stock,
            performed_by=ctx.user.id,
            notes="Initial opening stock on product creation",
        )

    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="PRODUCT_CREATED",
            entity_type="product",
            entity_id=product.id,
            new_state={"sku": product.sku, "name": product.name},
        )
    )
    db.commit()

    positions = get_inventory_product_positions(db, ctx.business.id)
    created_pos = next(p for p in positions if p.product_id == product.id)
    return InventoryProductOut(**{k: getattr(created_pos, k) for k in InventoryProductOut.model_fields})


@router.patch("/products/{product_id}", response_model=InventoryProductOut)
def update_product(
    product_id: uuid.UUID,
    payload: UpdateProductRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> InventoryProductOut:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.business_id == ctx.business.id,
        )
    )
    if product is None:
        raise NotFoundError(f"Product {product_id} not found.")

    new_reorder = (
        payload.reorder_point if payload.reorder_point is not None else product.reorder_point
    )
    new_target = (
        payload.target_stock_quantity
        if payload.target_stock_quantity is not None
        else product.target_stock_quantity
    )
    if new_target < new_reorder:
        raise BusinessRuleError("target_stock_quantity must be >= reorder_point.")

    if payload.name is not None:
        product.name = payload.name
    if payload.category_id is not None:
        cat = db.scalar(
            select(ProductCategory).where(
                ProductCategory.id == payload.category_id,
                ProductCategory.business_id == ctx.business.id,
            )
        )
        if cat is None:
            raise NotFoundError("ProductCategory not found.")
        product.category_id = payload.category_id
    if payload.unit_cost is not None:
        product.unit_cost = payload.unit_cost
    if payload.selling_price is not None:
        product.selling_price = payload.selling_price
    product.reorder_point = new_reorder
    product.target_stock_quantity = new_target
    if payload.is_active is not None:
        product.is_active = payload.is_active

    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="PRODUCT_UPDATED",
            entity_type="product",
            entity_id=product.id,
            new_state={
                "reorder_point": str(product.reorder_point),
                "target_stock_quantity": str(product.target_stock_quantity),
            },
        )
    )
    db.commit()

    positions = get_inventory_product_positions(db, ctx.business.id)
    updated_pos = next((p for p in positions if p.product_id == product.id), None)
    if updated_pos is None:
        raise NotFoundError("Updated product is inactive.")
    return InventoryProductOut(**{k: getattr(updated_pos, k) for k in InventoryProductOut.model_fields})


@router.get("/suppliers", response_model=list[SupplierSummaryOut])
def get_suppliers(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[SupplierSummaryOut]:
    suppliers = db.scalars(
        select(Supplier)
        .where(Supplier.business_id == ctx.business.id)
        .order_by(Supplier.is_active.desc(), Supplier.name.asc())
    ).all()
    offers = db.scalars(
        select(SupplierProduct).where(SupplierProduct.business_id == ctx.business.id)
    ).all()

    by_supplier: dict[uuid.UUID, list[SupplierProduct]] = {}
    for offer in offers:
        by_supplier.setdefault(offer.supplier_id, []).append(offer)

    summaries: list[SupplierSummaryOut] = []
    for sup in suppliers:
        sup_offers = by_supplier.get(sup.id, [])
        min_lt = min((o.lead_time_days for o in sup_offers), default=None)
        avg_price = (
            sum((o.unit_price for o in sup_offers), Decimal("0")) / Decimal(len(sup_offers))
            if sup_offers
            else None
        )
        summaries.append(
            SupplierSummaryOut(
                id=sup.id,
                name=sup.name,
                email=sup.email,
                phone=sup.phone,
                is_active=sup.is_active,
                offered_products_count=len(sup_offers),
                min_lead_time_days=min_lt,
                avg_unit_price=avg_price,
            )
        )
    return summaries


@router.post("/suppliers", response_model=SupplierSummaryOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: CreateSupplierRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> SupplierSummaryOut:
    existing = db.scalar(
        select(Supplier).where(
            Supplier.business_id == ctx.business.id,
            Supplier.name == payload.name,
        )
    )
    if existing is not None:
        raise BusinessRuleError(f"Supplier '{payload.name}' already exists.")

    supplier = Supplier(
        business_id=ctx.business.id,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
    )
    db.add(supplier)
    db.flush()
    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="SUPPLIER_CREATED",
            entity_type="supplier",
            entity_id=supplier.id,
            new_state={"name": supplier.name},
        )
    )
    db.commit()
    return SupplierSummaryOut(
        id=supplier.id,
        name=supplier.name,
        email=supplier.email,
        phone=supplier.phone,
        is_active=supplier.is_active,
        offered_products_count=0,
        min_lead_time_days=None,
        avg_unit_price=None,
    )


@router.post("/supplier-products", status_code=status.HTTP_201_CREATED)
def upsert_supplier_offer(
    payload: UpsertSupplierOfferRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> dict:
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == payload.supplier_id,
            Supplier.business_id == ctx.business.id,
        )
    )
    if supplier is None:
        raise NotFoundError("Supplier not found.")
    product = db.scalar(
        select(Product).where(
            Product.id == payload.product_id,
            Product.business_id == ctx.business.id,
        )
    )
    if product is None:
        raise NotFoundError("Product not found.")

    offer = db.scalar(
        select(SupplierProduct).where(
            SupplierProduct.business_id == ctx.business.id,
            SupplierProduct.supplier_id == payload.supplier_id,
            SupplierProduct.product_id == payload.product_id,
        )
    )
    now = datetime.now(timezone.utc)
    if offer is None:
        offer = SupplierProduct(
            business_id=ctx.business.id,
            supplier_id=payload.supplier_id,
            product_id=payload.product_id,
            supplier_sku=payload.supplier_sku,
            unit_price=payload.unit_price,
            minimum_order_quantity=payload.minimum_order_quantity,
            pack_size=payload.pack_size,
            lead_time_days=payload.lead_time_days,
            availability_status=payload.availability_status,
            price_effective_at=now,
        )
        db.add(offer)
    else:
        offer.supplier_sku = payload.supplier_sku
        offer.unit_price = payload.unit_price
        offer.minimum_order_quantity = payload.minimum_order_quantity
        offer.pack_size = payload.pack_size
        offer.lead_time_days = payload.lead_time_days
        offer.availability_status = payload.availability_status
        offer.price_effective_at = now
    db.commit()
    return {"supplier_product_id": str(offer.id), "status": "saved"}


@router.get("/purchase-orders", response_model=list[PurchaseOrderWithItemsOut])
def get_purchase_orders(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[PurchaseOrderWithItemsOut]:
    rows = db.execute(
        select(PurchaseOrder, Supplier.name)
        .join(
            Supplier,
            (Supplier.id == PurchaseOrder.supplier_id)
            & (Supplier.business_id == PurchaseOrder.business_id),
        )
        .where(PurchaseOrder.business_id == ctx.business.id)
        .order_by(PurchaseOrder.created_at.desc())
    ).all()
    results: list[PurchaseOrderWithItemsOut] = []
    for po, supplier_name in rows:
        items = db.scalars(
            select(PurchaseOrderItem).where(
                PurchaseOrderItem.business_id == ctx.business.id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
        ).all()
        results.append(
            PurchaseOrderWithItemsOut(
                id=po.id,
                po_number=po.po_number,
                supplier_id=po.supplier_id,
                supplier_name=supplier_name,
                status=po.status,
                version=po.version,
                currency_code=po.currency_code,
                subtotal=po.subtotal,
                tax_amount=po.tax_amount,
                total_amount=po.total_amount,
                notes=po.notes,
                created_at=po.created_at,
                items=[
                    PendingApprovalItemOut(
                        product_id=item.product_id,
                        sku=item.product_sku_snapshot,
                        product_name=item.product_name_snapshot,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        line_total=item.line_total,
                    )
                    for item in items
                ],
            )
        )
    return results


@router.get("/inventory/low-stock", response_model=list[LowStockItemOut])
def get_low_stock(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[LowStockItemOut]:
    items = get_low_stock_products(db, ctx.business.id)
    return [
        LowStockItemOut(**{k: getattr(item, k) for k in LowStockItemOut.model_fields})
        for item in items
    ]


@router.post("/inventory/movements", response_model=StockMovementResponse)
def post_stock_movement(
    payload: StockMovementRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> StockMovementResponse:
    movement = record_stock_movement(
        db,
        business_id=ctx.business.id,
        product_id=payload.product_id,
        location_id=payload.location_id,
        movement_type=payload.movement_type,
        quantity_change=payload.quantity_change,
        performed_by=ctx.user.id,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(movement)
    return StockMovementResponse.model_validate(movement)


@router.get("/products/{product_id}/suppliers", response_model=list[SupplierOfferOut])
def get_product_suppliers(
    product_id: uuid.UUID,
    desired_quantity: Decimal = Query(default=Decimal("1"), gt=0),
    prioritize_lead_time: bool = Query(default=False),
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[SupplierOfferOut]:
    offers = compare_suppliers_for_product(
        db,
        ctx.business.id,
        product_id,
        desired_quantity,
        prioritize_lead_time=prioritize_lead_time,
    )
    return [SupplierOfferOut(**asdict(offer)) for offer in offers]


@router.post("/products/{product_id}/quick-po", response_model=QuickDraftPOResponse)
def post_quick_draft_po(
    product_id: uuid.UUID,
    payload: QuickDraftPORequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> QuickDraftPOResponse:
    line, note = plan_quick_draft_po_for_product(
        db,
        business_id=ctx.business.id,
        product_id=product_id,
        supplier_id=payload.supplier_id,
    )
    po = create_purchase_order_draft(
        db,
        business_id=ctx.business.id,
        supplier_id=payload.supplier_id,
        items=[line],
        created_by=ctx.user.id,
        notes=note,
        actor_type="USER",
    )
    approval_req = submit_po_for_approval(
        db,
        business_id=ctx.business.id,
        purchase_order_id=po.id,
        requested_by=ctx.user.id,
    )
    db.commit()
    db.refresh(po)
    db.refresh(approval_req)
    return QuickDraftPOResponse(
        purchase_order=PurchaseOrderOut.model_validate(po),
        approval_request=ApprovalRequestOut.model_validate(approval_req),
        message=(
            f"Prepared {po.po_number} for {line.quantity} unit(s) "
            f"({po.currency_code} {po.total_amount:,.2f}) and queued for approval."
        ),
    )


@router.post("/purchasing/recommendations", response_model=BudgetRecommendationPlanOut)
def post_reorder_recommendations(
    payload: ReorderRecommendationRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> BudgetRecommendationPlanOut:
    plan = recommend_reorders_within_budget(
        db,
        ctx.business.id,
        payload.budget,
        prioritize_fast_for_out_of_stock=payload.prioritize_fast_for_out_of_stock,
    )
    return BudgetRecommendationPlanOut(**asdict(plan))


@router.post("/purchase-orders", response_model=PurchaseOrderOut)
def post_purchase_order(
    payload: CreatePurchaseOrderRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    po = create_purchase_order_draft(
        db,
        business_id=ctx.business.id,
        supplier_id=payload.supplier_id,
        items=[
            PurchaseOrderLineInput(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                tax_rate=item.tax_rate,
            )
            for item in payload.items
        ],
        created_by=ctx.user.id,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
    )
    db.commit()
    db.refresh(po)
    return PurchaseOrderOut.model_validate(po)


@router.patch("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderOut)
def patch_purchase_order(
    purchase_order_id: uuid.UUID,
    payload: UpdatePurchaseOrderRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    po = update_purchase_order_items(
        db,
        business_id=ctx.business.id,
        purchase_order_id=purchase_order_id,
        items=[
            PurchaseOrderLineInput(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                tax_rate=item.tax_rate,
            )
            for item in payload.items
        ],
        updated_by=ctx.user.id,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(po)
    return PurchaseOrderOut.model_validate(po)


@router.post("/purchase-orders/{purchase_order_id}/submit", response_model=ApprovalRequestOut)
def post_submit_po(
    purchase_order_id: uuid.UUID,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> ApprovalRequestOut:
    req = submit_po_for_approval(
        db,
        business_id=ctx.business.id,
        purchase_order_id=purchase_order_id,
        requested_by=ctx.user.id,
    )
    db.commit()
    db.refresh(req)
    return ApprovalRequestOut.model_validate(req)


@router.get("/approvals/pending", response_model=list[PendingApprovalDetailOut])
def get_pending_approvals(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[PendingApprovalDetailOut]:
    rows = db.execute(
        select(ApprovalRequest, PurchaseOrder, Supplier.name)
        .join(
            PurchaseOrder,
            (PurchaseOrder.id == ApprovalRequest.purchase_order_id)
            & (PurchaseOrder.business_id == ApprovalRequest.business_id),
        )
        .join(
            Supplier,
            (Supplier.id == PurchaseOrder.supplier_id)
            & (Supplier.business_id == PurchaseOrder.business_id),
        )
        .where(
            ApprovalRequest.business_id == ctx.business.id,
            ApprovalRequest.status == "PENDING",
        )
        .order_by(ApprovalRequest.requested_at.desc())
    ).all()

    result: list[PendingApprovalDetailOut] = []
    for req, po, supplier_name in rows:
        items = db.scalars(
            select(PurchaseOrderItem).where(
                PurchaseOrderItem.business_id == ctx.business.id,
                PurchaseOrderItem.purchase_order_id == po.id,
            )
        ).all()
        result.append(
            PendingApprovalDetailOut(
                id=req.id,
                purchase_order_id=req.purchase_order_id,
                purchase_order_version=req.purchase_order_version,
                content_hash=req.content_hash,
                status=req.status,
                requested_at=req.requested_at,
                po_number=po.po_number,
                supplier_name=supplier_name,
                currency_code=po.currency_code,
                total_amount=po.total_amount,
                items=[
                    PendingApprovalItemOut(
                        product_id=item.product_id,
                        sku=item.product_sku_snapshot,
                        product_name=item.product_name_snapshot,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        line_total=item.line_total,
                    )
                    for item in items
                ],
            )
        )
    return result


@router.get("/workflows", response_model=list[WorkflowSummaryOut])
def get_workflows(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[WorkflowSummaryOut]:
    wfs = db.scalars(
        select(Workflow)
        .where(Workflow.business_id == ctx.business.id)
        .order_by(Workflow.started_at.desc())
        .limit(25)
    ).all()
    counts = dict(
        db.execute(
            select(WorkflowEvent.workflow_id, func.count(WorkflowEvent.id))
            .where(WorkflowEvent.business_id == ctx.business.id)
            .group_by(WorkflowEvent.workflow_id)
        ).all()
    )
    return [
        WorkflowSummaryOut(
            id=wf.id,
            workflow_type=wf.workflow_type,
            status=wf.status,
            user_request=wf.user_request,
            current_step=wf.current_step,
            thread_id=wf.thread_id,
            started_at=wf.started_at,
            completed_at=wf.completed_at,
            events_count=counts.get(wf.id, 0),
        )
        for wf in wfs
    ]


@router.get("/audit-logs", response_model=list[AuditLogOut])
def get_audit_logs(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.business_id == ctx.business.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
    ).all()
    return [AuditLogOut.model_validate(log) for log in logs]


@router.post("/approvals/{approval_request_id}/decide", response_model=ApprovalDecisionOut)
def post_decide_approval(
    approval_request_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> ApprovalDecisionOut:
    decision = decide_approval(
        db,
        business_id=ctx.business.id,
        approval_request_id=approval_request_id,
        decided_by=ctx.user.id,
        decision=payload.decision,
        comments=payload.comments,
    )
    db.commit()
    db.refresh(decision)
    return ApprovalDecisionOut.model_validate(decision)


@router.post("/purchase-orders/{purchase_order_id}/execute", response_model=PurchaseOrderOut)
def post_execute_po(
    purchase_order_id: uuid.UUID,
    payload: ExecutePurchaseOrderRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    po = execute_approved_purchase_order(
        db,
        business_id=ctx.business.id,
        purchase_order_id=purchase_order_id,
        executed_by=ctx.user.id,
        location_id=payload.location_id,
        receive_stock=payload.receive_stock,
    )
    db.commit()
    db.refresh(po)
    return PurchaseOrderOut.model_validate(po)


@router.get("/customers", response_model=list[CustomerOut])
def get_customers(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[CustomerOut]:
    rows = db.scalars(
        select(Customer)
        .where(Customer.business_id == ctx.business.id)
        .order_by(Customer.name.asc())
    ).all()
    return [CustomerOut.model_validate(row) for row in rows]


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CreateCustomerRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> CustomerOut:
    existing = db.scalar(
        select(Customer).where(
            Customer.business_id == ctx.business.id,
            Customer.customer_code == payload.customer_code,
        )
    )
    if existing is not None:
        raise BusinessRuleError(f"Customer code '{payload.customer_code}' already exists.")

    customer = Customer(
        business_id=ctx.business.id,
        customer_code=payload.customer_code,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        billing_address=payload.billing_address,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.get("/invoices", response_model=list[InvoiceSummaryOut])
def get_all_invoices(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[InvoiceSummaryOut]:
    summaries = list_invoices(db, ctx.business.id)
    return [InvoiceSummaryOut(**asdict(s)) for s in summaries]


@router.post("/invoices", response_model=InvoiceSummaryOut, status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: CreateInvoiceRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> InvoiceSummaryOut:
    if payload.due_date < payload.invoice_date:
        raise BusinessRuleError("due_date must be >= invoice_date.")

    customer = db.scalar(
        select(Customer).where(
            Customer.id == payload.customer_id,
            Customer.business_id == ctx.business.id,
        )
    )
    if customer is None:
        raise NotFoundError("Customer not found for this business.")

    existing = db.scalar(
        select(Invoice).where(
            Invoice.business_id == ctx.business.id,
            Invoice.invoice_number == payload.invoice_number,
        )
    )
    if existing is not None:
        raise BusinessRuleError(f"Invoice '{payload.invoice_number}' already exists.")

    invoice = Invoice(
        business_id=ctx.business.id,
        customer_id=payload.customer_id,
        invoice_number=payload.invoice_number,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        currency_code=ctx.business.currency_code,
        total_amount=payload.total_amount,
        status="ISSUED",
    )
    db.add(invoice)
    db.flush()
    db.add(
        AuditLog(
            business_id=ctx.business.id,
            actor_user_id=ctx.user.id,
            actor_type="USER",
            action="INVOICE_CREATED",
            entity_type="invoice",
            entity_id=invoice.id,
            new_state={
                "invoice_number": invoice.invoice_number,
                "total_amount": str(invoice.total_amount),
            },
        )
    )
    db.commit()
    return InvoiceSummaryOut(**asdict(get_invoice_summary(db, ctx.business.id, invoice.id)))


@router.get("/invoices/overdue", response_model=list[InvoiceSummaryOut])
def get_overdue_invoices(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[InvoiceSummaryOut]:
    summaries = list_overdue_invoices(db, ctx.business.id)
    return [InvoiceSummaryOut(**asdict(s)) for s in summaries]


@router.post("/invoices/{invoice_id}/payments")
def post_invoice_payment(
    invoice_id: uuid.UUID,
    payload: RecordInvoicePaymentRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> dict:
    payment = record_invoice_payment(
        db,
        business_id=ctx.business.id,
        invoice_id=invoice_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        recorded_by=ctx.user.id,
        reference=payload.reference,
    )
    db.commit()
    return {"payment_id": str(payment.id), "amount": str(payment.amount)}
