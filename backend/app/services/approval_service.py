import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ApprovalDecision,
    ApprovalRequest,
    AuditLog,
    BusinessMembership,
    PurchaseOrder,
    PurchaseOrderItem,
    Workflow,
    WorkflowEvent,
)
from app.services.inventory_service import (
    BusinessRuleError,
    NotFoundError,
    record_stock_movement,
)
from app.services.purchasing_service import compute_po_content_hash

APPROVER_ROLES = {"OWNER", "ADMIN", "MANAGER"}


def sync_workflows_for_purchase_order(
    db: Session,
    *,
    business_id: uuid.UUID,
    purchase_order: PurchaseOrder,
    event_type: str,
) -> None:
    """Update any agent workflow linked to this PO when its approval/execution advances."""
    wf_ids = list(
        dict.fromkeys(
            db.scalars(
                select(AuditLog.workflow_id).where(
                    AuditLog.business_id == business_id,
                    AuditLog.entity_type == "purchase_order",
                    AuditLog.entity_id == purchase_order.id,
                    AuditLog.workflow_id.is_not(None),
                )
            ).all()
        )
    )
    if not wf_ids:
        return

    now = datetime.now(timezone.utc)
    for wf_id in wf_ids:
        wf = db.scalar(
            select(Workflow).where(
                Workflow.id == wf_id,
                Workflow.business_id == business_id,
            )
        )
        if wf is None or wf.status in {"COMPLETED", "CANCELLED", "FAILED"}:
            continue

        linked_po_ids = list(
            dict.fromkeys(
                db.scalars(
                    select(AuditLog.entity_id).where(
                        AuditLog.business_id == business_id,
                        AuditLog.workflow_id == wf.id,
                        AuditLog.entity_type == "purchase_order",
                    )
                ).all()
            )
        )
        if not linked_po_ids:
            continue

        po_statuses = list(
            db.scalars(
                select(PurchaseOrder.status).where(
                    PurchaseOrder.business_id == business_id,
                    PurchaseOrder.id.in_(linked_po_ids),
                )
            ).all()
        )
        if not po_statuses:
            continue

        if all(st == "RECORDED" for st in po_statuses):
            wf.status = "COMPLETED"
            wf.current_step = "executed_and_received"
            wf.completed_at = now
        elif all(st in {"REJECTED", "CANCELLED", "EXPIRED"} for st in po_statuses):
            wf.status = "CANCELLED"
            wf.current_step = "rejected"
            wf.completed_at = now
        elif any(st == "APPROVED" for st in po_statuses) and not any(
            st == "PENDING_APPROVAL" for st in po_statuses
        ):
            wf.status = "WAITING_FOR_APPROVAL"
            wf.current_step = "approved_ready_to_execute"
        elif any(st == "RECORDED" for st in po_statuses):
            wf.current_step = "partially_executed"

        db.add(
            WorkflowEvent(
                business_id=business_id,
                workflow_id=wf.id,
                event_type=event_type,
                step_name=wf.current_step,
                details={
                    "po_number": purchase_order.po_number,
                    "po_status": purchase_order.status,
                },
            )
        )
    db.flush()


def submit_po_for_approval(
    db: Session,
    *,
    business_id: uuid.UUID,
    purchase_order_id: uuid.UUID,
    requested_by: uuid.UUID,
    expires_at: datetime | None = None,
    workflow_id: uuid.UUID | None = None,
    actor_type: str = "USER",
) -> ApprovalRequest:
    """Create a version- and hash-pinned ApprovalRequest for a PurchaseOrder."""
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
    if po.status not in {"DRAFT", "REQUIRES_REVIEW"}:
        raise BusinessRuleError(f"Cannot submit PO in status {po.status}.")

    items = db.scalars(
        select(PurchaseOrderItem).where(
            PurchaseOrderItem.business_id == business_id,
            PurchaseOrderItem.purchase_order_id == po.id,
        )
    ).all()
    if not items:
        raise BusinessRuleError("Cannot submit an empty purchase order for approval.")

    now = datetime.now(timezone.utc)
    stale_requests = db.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.business_id == business_id,
            ApprovalRequest.purchase_order_id == po.id,
            ApprovalRequest.status == "PENDING",
        )
    ).all()
    for stale in stale_requests:
        stale.status = "INVALIDATED"
        stale.resolved_at = now

    content_hash = compute_po_content_hash(po, list(items))
    previous_status = po.status
    po.status = "PENDING_APPROVAL"

    approval_req = ApprovalRequest(
        business_id=business_id,
        purchase_order_id=po.id,
        purchase_order_version=po.version,
        content_hash=content_hash,
        requested_by=requested_by,
        status="PENDING",
        requested_at=now,
        expires_at=expires_at,
    )
    db.add(approval_req)
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=requested_by,
            actor_type=actor_type,
            action="PURCHASE_ORDER_SUBMITTED",
            entity_type="purchase_order",
            entity_id=po.id,
            previous_state={"status": previous_status, "version": po.version},
            new_state={
                "status": po.status,
                "version": po.version,
                "approval_request_id": str(approval_req.id),
                "content_hash": content_hash,
            },
            workflow_id=workflow_id,
        )
    )
    db.flush()
    return approval_req


def decide_approval(
    db: Session,
    *,
    business_id: uuid.UUID,
    approval_request_id: uuid.UUID,
    decided_by: uuid.UUID,
    decision: str,
    comments: str | None = None,
    workflow_id: uuid.UUID | None = None,
) -> ApprovalDecision:
    """Record an authorized human approval/rejection if version and hash match."""
    if decision not in {"APPROVED", "REJECTED"}:
        raise BusinessRuleError("Decision must be 'APPROVED' or 'REJECTED'.")

    membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.business_id == business_id,
            BusinessMembership.user_id == decided_by,
            BusinessMembership.is_active.is_(True),
        )
    )
    if membership is None or membership.role not in APPROVER_ROLES:
        raise BusinessRuleError("User is not authorized to approve purchase orders.")

    approval_req = db.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval_request_id,
            ApprovalRequest.business_id == business_id,
        )
        .with_for_update()
    )
    if approval_req is None:
        raise NotFoundError(f"ApprovalRequest {approval_request_id} not found.")
    if approval_req.status != "PENDING":
        raise BusinessRuleError(f"ApprovalRequest is already {approval_req.status}.")

    po = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.id == approval_req.purchase_order_id,
            PurchaseOrder.business_id == business_id,
        )
        .with_for_update()
    )
    if po is None:
        raise NotFoundError("Associated PurchaseOrder not found.")

    now = datetime.now(timezone.utc)
    if approval_req.expires_at is not None and approval_req.expires_at <= now:
        approval_req.status = "EXPIRED"
        approval_req.resolved_at = now
        po.status = "EXPIRED"
        db.flush()
        raise BusinessRuleError("ApprovalRequest has expired.")

    items = db.scalars(
        select(PurchaseOrderItem).where(
            PurchaseOrderItem.business_id == business_id,
            PurchaseOrderItem.purchase_order_id == po.id,
        )
    ).all()
    current_hash = compute_po_content_hash(po, list(items))
    if (
        po.version != approval_req.purchase_order_version
        or current_hash != approval_req.content_hash
    ):
        approval_req.status = "INVALIDATED"
        approval_req.resolved_at = now
        po.status = "REQUIRES_REVIEW"
        db.flush()
        raise BusinessRuleError(
            "Purchase order was modified after approval submission; re-submission required."
        )

    approval_decision = ApprovalDecision(
        business_id=business_id,
        approval_request_id=approval_req.id,
        decided_by=decided_by,
        decision=decision,
        comments=comments,
        decided_at=now,
    )
    db.add(approval_decision)

    previous_po_status = po.status
    approval_req.status = decision
    approval_req.resolved_at = now
    po.status = decision
    db.flush()

    action = (
        "PURCHASE_ORDER_APPROVED" if decision == "APPROVED" else "PURCHASE_ORDER_REJECTED"
    )
    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=decided_by,
            actor_type="USER",
            action=action,
            entity_type="purchase_order",
            entity_id=po.id,
            previous_state={"status": previous_po_status, "version": po.version},
            new_state={
                "status": po.status,
                "version": po.version,
                "approval_decision_id": str(approval_decision.id),
                "comments": comments,
            },
            workflow_id=workflow_id,
        )
    )
    sync_workflows_for_purchase_order(
        db,
        business_id=business_id,
        purchase_order=po,
        event_type=action,
    )
    db.flush()
    return approval_decision


def execute_approved_purchase_order(
    db: Session,
    *,
    business_id: uuid.UUID,
    purchase_order_id: uuid.UUID,
    executed_by: uuid.UUID,
    location_id: uuid.UUID | None = None,
    receive_stock: bool = False,
    workflow_id: uuid.UUID | None = None,
    actor_type: str = "USER",
) -> PurchaseOrder:
    """Execute/record an approved purchase order and optionally receive stock."""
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
    if po.status != "APPROVED":
        raise BusinessRuleError(f"PurchaseOrder must be APPROVED to execute (current: {po.status}).")

    items = db.scalars(
        select(PurchaseOrderItem).where(
            PurchaseOrderItem.business_id == business_id,
            PurchaseOrderItem.purchase_order_id == po.id,
        )
    ).all()
    current_hash = compute_po_content_hash(po, list(items))

    matching_approval = db.scalar(
        select(ApprovalRequest)
        .join(
            ApprovalDecision,
            (ApprovalDecision.approval_request_id == ApprovalRequest.id)
            & (ApprovalDecision.business_id == ApprovalRequest.business_id),
        )
        .where(
            ApprovalRequest.business_id == business_id,
            ApprovalRequest.purchase_order_id == po.id,
            ApprovalRequest.purchase_order_version == po.version,
            ApprovalRequest.content_hash == current_hash,
            ApprovalRequest.status == "APPROVED",
            ApprovalDecision.decision == "APPROVED",
        )
    )
    if matching_approval is None:
        raise BusinessRuleError("No valid matching approval found for current PO version.")

    if receive_stock:
        if location_id is None:
            raise BusinessRuleError("location_id is required when receive_stock is True.")
        for item in items:
            record_stock_movement(
                db,
                business_id=business_id,
                product_id=item.product_id,
                location_id=location_id,
                movement_type="STOCK_RECEIVED",
                quantity_change=item.quantity,
                performed_by=executed_by,
                reference_type="purchase_order",
                reference_id=po.id,
                notes=f"Received against {po.po_number}",
            )

    po.status = "RECORDED"
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=executed_by,
            actor_type=actor_type,
            action="PURCHASE_ORDER_RECORDED",
            entity_type="purchase_order",
            entity_id=po.id,
            previous_state={"status": "APPROVED", "version": po.version},
            new_state={
                "status": "RECORDED",
                "version": po.version,
                "receive_stock": receive_stock,
            },
            workflow_id=workflow_id,
        )
    )
    sync_workflows_for_purchase_order(
        db,
        business_id=business_id,
        purchase_order=po,
        event_type="PURCHASE_ORDER_RECORDED",
    )
    db.flush()
    return po
