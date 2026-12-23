from dataclasses import asdict
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext, get_business_context
from app.db.session import get_db
from app.models import (
    ApprovalRequest,
    AuditLog,
    InventoryLocation,
    InventoryStock,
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
    CreatePurchaseOrderRequest,
    ExecutePurchaseOrderRequest,
    InventoryProductOut,
    InvoiceSummaryOut,
    LowStockItemOut,
    OverviewOut,
    PendingApprovalDetailOut,
    PendingApprovalItemOut,
    PurchaseOrderDetailOut,
    PurchaseOrderOut,
    RecordInvoicePaymentRequest,
    ReorderRecommendationRequest,
    StockMovementRequest,
    StockMovementResponse,
    SupplierOfferOut,
    SupplierSummaryOut,
    WorkflowSummaryOut,
)
from app.services import (
    PurchaseOrderLineInput,
    compare_suppliers_for_product,
    create_purchase_order_draft,
    decide_approval,
    execute_approved_purchase_order,
    get_low_stock_products,
    list_overdue_invoices,
    recommend_reorders_within_budget,
    record_invoice_payment,
    record_stock_movement,
    submit_po_for_approval,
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
        total_products=total_products,
        low_stock_count=len(low_stock),
        out_of_stock_count=sum(1 for item in low_stock if item.is_out_of_stock),
        active_suppliers_count=active_suppliers,
        pending_approvals_count=pending_approvals,
        overdue_invoices_count=len(overdue),
        overdue_balance_total=overdue_total,
        default_location_id=default_loc,
    )


@router.get("/inventory/products", response_model=list[InventoryProductOut])
def get_inventory_products(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[InventoryProductOut]:
    categories = {
        c.id: c.name
        for c in db.scalars(
            select(ProductCategory).where(ProductCategory.business_id == ctx.business.id)
        ).all()
    }
    stock_totals: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
    for row in db.scalars(
        select(InventoryStock).where(InventoryStock.business_id == ctx.business.id)
    ).all():
        on_hand, reserved = stock_totals.get(row.product_id, (Decimal("0"), Decimal("0")))
        stock_totals[row.product_id] = (
            on_hand + row.quantity_on_hand,
            reserved + row.quantity_reserved,
        )

    products = db.scalars(
        select(Product)
        .where(Product.business_id == ctx.business.id, Product.is_active.is_(True))
        .order_by(Product.sku.asc())
    ).all()
    result: list[InventoryProductOut] = []
    for p in products:
        on_hand, reserved = stock_totals.get(p.id, (Decimal("0"), Decimal("0")))
        available = on_hand - reserved
        result.append(
            InventoryProductOut(
                product_id=p.id,
                sku=p.sku,
                name=p.name,
                category_name=categories.get(p.category_id) if p.category_id else None,
                unit=p.unit,
                unit_cost=p.unit_cost,
                selling_price=p.selling_price,
                on_hand_quantity=on_hand,
                reserved_quantity=reserved,
                available_quantity=available,
                reorder_point=p.reorder_point,
                target_stock_quantity=p.target_stock_quantity,
                is_low_stock=available <= p.reorder_point,
                is_out_of_stock=available <= 0,
            )
        )
    return result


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


@router.get("/purchase-orders", response_model=list[PurchaseOrderDetailOut])
def get_purchase_orders(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[PurchaseOrderDetailOut]:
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
    return [
        PurchaseOrderDetailOut(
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
        )
        for po, supplier_name in rows
    ]


@router.get("/inventory/low-stock", response_model=list[LowStockItemOut])
def get_low_stock(
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> list[LowStockItemOut]:
    items = get_low_stock_products(db, ctx.business.id)
    return [LowStockItemOut(**asdict(item)) for item in items]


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
