from dataclasses import asdict
from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.models import ApprovalRequest, PurchaseOrder
from app.services import (
    PurchaseOrderLineInput,
    compare_suppliers_for_product,
    create_purchase_order_draft,
    get_low_stock_products,
    list_overdue_invoices,
    recommend_reorders_within_budget,
    submit_po_for_approval,
)
from app.services.purchasing_service import BudgetRecommendationPlan


def tool_get_inventory_alerts(db: Session, business_id: uuid.UUID) -> list[dict]:
    """Retrieve deterministic low-stock and out-of-stock alerts."""
    items = get_low_stock_products(db, business_id)
    return [asdict(item) for item in items]


def tool_compare_suppliers(
    db: Session,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    desired_quantity: Decimal,
    prioritize_lead_time: bool = False,
) -> list[dict]:
    """Retrieve ranked eligible supplier offers for a product."""
    offers = compare_suppliers_for_product(
        db,
        business_id,
        product_id,
        desired_quantity,
        prioritize_lead_time=prioritize_lead_time,
    )
    return [asdict(offer) for offer in offers]


def tool_recommend_reorders_within_budget(
    db: Session,
    business_id: uuid.UUID,
    budget: Decimal,
    prioritize_fast_for_out_of_stock: bool = True,
    excluded_supplier_names: list[str] | None = None,
    included_supplier_names: list[str] | None = None,
) -> BudgetRecommendationPlan:
    """Compute a budget-constrained reorder plan across low-stock items."""
    return recommend_reorders_within_budget(
        db,
        business_id,
        budget,
        prioritize_fast_for_out_of_stock=prioritize_fast_for_out_of_stock,
        excluded_supplier_names=excluded_supplier_names,
        included_supplier_names=included_supplier_names,
    )


def tool_get_overdue_invoices(db: Session, business_id: uuid.UUID) -> list[dict]:
    """Retrieve overdue customer invoices using business-local timezone."""
    invoices = list_overdue_invoices(db, business_id)
    return [asdict(inv) for inv in invoices]


def tool_create_draft_pos_for_approval(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    plan: BudgetRecommendationPlan,
    workflow_id: uuid.UUID,
) -> tuple[list[PurchaseOrder], list[ApprovalRequest]]:
    """Persist draft PurchaseOrders and PENDING ApprovalRequests (never auto-approves)."""
    created_pos: list[PurchaseOrder] = []
    approval_requests: list[ApprovalRequest] = []

    for index, proposed in enumerate(plan.proposed_orders, start=1):
        lines = [
            PurchaseOrderLineInput(
                product_id=line.product_id,
                quantity=line.quantity,
                unit_price=line.unit_price,
                tax_rate=line.tax_rate,
            )
            for line in proposed.lines
        ]
        po = create_purchase_order_draft(
            db,
            business_id=business_id,
            supplier_id=proposed.supplier_id,
            items=lines,
            created_by=user_id,
            notes=f"Agent draft from workflow {workflow_id}",
            idempotency_key=f"wf:{workflow_id}:po:{index}:{proposed.supplier_id}",
            workflow_id=workflow_id,
            actor_type="AGENT",
        )
        req = submit_po_for_approval(
            db,
            business_id=business_id,
            purchase_order_id=po.id,
            requested_by=user_id,
            workflow_id=workflow_id,
            actor_type="AGENT",
        )
        created_pos.append(po)
        approval_requests.append(req)

    return created_pos, approval_requests
