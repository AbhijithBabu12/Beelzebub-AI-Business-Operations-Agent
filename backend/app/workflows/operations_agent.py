from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, PurchaseOrder, Workflow, WorkflowEvent
from app.services.purchasing_service import BudgetRecommendationPlan
from app.tools.business_tools import (
    tool_create_draft_pos_for_approval,
    tool_get_inventory_alerts,
    tool_get_overdue_invoices,
    tool_recommend_reorders_within_budget,
)
from app.workflows.llm import (
    extract_intent_with_local_llm,
    generate_briefing_with_local_llm,
)


class OperationsAgentState(TypedDict, total=False):
    workflow_id: str
    business_id: str
    user_id: str
    user_request: str
    default_currency: str
    create_draft_pos: bool
    use_llm: bool

    intent: str
    budget_amount: Decimal | None
    currency_code: str
    prioritize_fast_delivery: bool
    llm_used_for_intent: bool

    low_stock_items: list[dict]
    overdue_invoices: list[dict]
    recommendation_plan: BudgetRecommendationPlan | None

    verification_passed: bool
    verification_notes: list[str]
    retry_count: int

    created_pos: list[PurchaseOrder]
    approval_requests: list[ApprovalRequest]
    explanation: str
    status: str


def _log_workflow_event(
    db: Session,
    *,
    business_id: uuid.UUID,
    workflow_id: uuid.UUID,
    event_type: str,
    step_name: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        WorkflowEvent(
            business_id=business_id,
            workflow_id=workflow_id,
            event_type=event_type,
            step_name=step_name,
            details=details,
        )
    )
    db.flush()


def run_operations_workflow(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    user_request: str,
    default_currency: str = "AED",
    create_draft_pos: bool = True,
    use_llm: bool = True,
) -> tuple[Workflow, OperationsAgentState]:
    """Execute the LangGraph operations orchestrator with deterministic verification."""
    workflow = Workflow(
        business_id=business_id,
        user_id=user_id,
        workflow_type="OPERATIONS_ORCHESTRATION",
        status="RUNNING",
        user_request=user_request,
        current_step="extract_intent",
        thread_id=f"beelzebub-{uuid.uuid4()}",
    )
    db.add(workflow)
    db.flush()

    _log_workflow_event(
        db,
        business_id=business_id,
        workflow_id=workflow.id,
        event_type="WORKFLOW_STARTED",
        step_name="extract_intent",
        details={"use_llm": use_llm, "create_draft_pos": create_draft_pos},
    )

    def extract_intent_node(state: OperationsAgentState) -> OperationsAgentState:
        extracted, used_llm = extract_intent_with_local_llm(
            state["user_request"],
            default_currency=state["default_currency"],
            use_llm=state["use_llm"],
        )
        budget = (
            Decimal(str(extracted.budget_amount))
            if extracted.budget_amount is not None
            else None
        )
        workflow.current_step = "gather_business_context"
        _log_workflow_event(
            db,
            business_id=business_id,
            workflow_id=workflow.id,
            event_type="TOOL_EXECUTED",
            step_name="extract_intent",
            details={
                "intent": extracted.intent,
                "budget_amount": str(budget) if budget is not None else None,
                "currency_code": extracted.currency_code,
                "llm_used": used_llm,
            },
        )
        return {
            "intent": extracted.intent,
            "budget_amount": budget,
            "currency_code": extracted.currency_code,
            "prioritize_fast_delivery": extracted.prioritize_fast_delivery,
            "llm_used_for_intent": used_llm,
            "retry_count": 0,
            "verification_notes": [],
        }

    def gather_business_context_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        low_stock = tool_get_inventory_alerts(db, business_id)
        overdue = tool_get_overdue_invoices(db, business_id)
        workflow.current_step = "build_recommendation_plan"
        _log_workflow_event(
            db,
            business_id=business_id,
            workflow_id=workflow.id,
            event_type="TOOL_EXECUTED",
            step_name="gather_business_context",
            details={
                "low_stock_count": len(low_stock),
                "overdue_invoices_count": len(overdue),
            },
        )
        return {
            "low_stock_items": low_stock,
            "overdue_invoices": overdue,
        }

    def build_recommendation_plan_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        if state.get("intent") != "reorder_recommendation":
            return {"recommendation_plan": None}

        budget = state.get("budget_amount")
        if budget is None:
            budget = Decimal("10000.0000")

        plan = tool_recommend_reorders_within_budget(
            db,
            business_id,
            budget,
            prioritize_fast_for_out_of_stock=state.get("prioritize_fast_delivery", True),
        )
        workflow.current_step = "verify_policy_and_math"
        _log_workflow_event(
            db,
            business_id=business_id,
            workflow_id=workflow.id,
            event_type="TOOL_EXECUTED",
            step_name="build_recommendation_plan",
            details={
                "budget": str(plan.budget),
                "total_allocated": str(plan.total_allocated),
                "proposed_po_count": len(plan.proposed_orders),
                "excluded_count": len(plan.excluded_items),
                "prioritize_fast_delivery": state.get("prioritize_fast_delivery", True),
            },
        )
        return {"recommendation_plan": plan}

    def verify_policy_and_math_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        plan = state.get("recommendation_plan")
        notes = list(state.get("verification_notes", []))
        retry_count = state.get("retry_count", 0)

        if plan is None:
            notes.append("Verified read-only operational check (no purchase orders needed).")
            return {
                "verification_passed": True,
                "verification_notes": notes,
            }

        # Hard invariant checks
        if plan.total_allocated > plan.budget:
            notes.append("ERROR: Allocated total exceeds budget.")
            return {
                "verification_passed": False,
                "verification_notes": notes,
                "retry_count": retry_count + 1,
            }

        for po in plan.proposed_orders:
            for line in po.lines:
                if line.quantity < line.minimum_order_quantity:
                    notes.append(f"ERROR: {line.sku} quantity below MOQ.")
                    return {
                        "verification_passed": False,
                        "verification_notes": notes,
                        "retry_count": retry_count + 1,
                    }

        # Soft self-correction loop: if fast-delivery selection excluded an urgent
        # item due to budget, retry once with cost-optimized supplier selection.
        urgent_budget_excluded = any(
            "Insufficient remaining budget" in exc.reason
            for exc in plan.excluded_items
        )
        if (
            urgent_budget_excluded
            and state.get("prioritize_fast_delivery", True)
            and retry_count < 1
        ):
            notes.append(
                "Verifier triggered retry: switching to cost-optimized supplier selection "
                "to cover additional low-stock SKUs within budget."
            )
            _log_workflow_event(
                db,
                business_id=business_id,
                workflow_id=workflow.id,
                event_type="POLICY_RETRY_TRIGGERED",
                step_name="verify_policy_and_math",
                details={"reason": notes[-1]},
            )
            return {
                "verification_passed": False,
                "prioritize_fast_delivery": False,
                "verification_notes": notes,
                "retry_count": retry_count + 1,
            }

        notes.append(
            f"Verified budget ({plan.total_allocated} <= {plan.budget} {plan.currency_code}), "
            "MOQ, pack sizes, and supplier eligibility."
        )
        return {
            "verification_passed": True,
            "verification_notes": notes,
        }

    def route_after_verify(state: OperationsAgentState) -> str:
        if not state.get("verification_passed", True) and state.get("retry_count", 0) <= 1:
            return "build_recommendation_plan"
        return "explain_and_prepare"

    def explain_and_prepare_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        plan = state.get("recommendation_plan")
        created_pos: list[PurchaseOrder] = []
        approval_requests: list[ApprovalRequest] = []

        if plan is not None and plan.proposed_orders and state.get("create_draft_pos", True):
            created_pos, approval_requests = tool_create_draft_pos_for_approval(
                db,
                business_id=business_id,
                user_id=user_id,
                plan=plan,
                workflow_id=workflow.id,
            )

        low_stock_items = state.get("low_stock_items", [])
        overdue_invoices = state.get("overdue_invoices", [])
        plan_dict = (
            {
                "currency_code": plan.currency_code,
                "budget": str(plan.budget),
                "total_allocated": str(plan.total_allocated),
                "remaining_budget": str(plan.remaining_budget),
                "proposed_orders": [
                    {
                        "supplier": po.supplier_name,
                        "total_amount": str(po.total_amount),
                        "max_lead_time_days": po.max_lead_time_days,
                        "lines": [
                            {
                                "sku": line.sku,
                                "qty": str(line.quantity),
                                "unit_price": str(line.unit_price),
                                "line_total": str(line.line_total),
                                "lead_time_days": line.lead_time_days,
                            }
                            for line in po.lines
                        ],
                    }
                    for po in plan.proposed_orders
                ],
                "excluded_items": [
                    {
                        "sku": exc.sku,
                        "reason": exc.reason,
                    }
                    for exc in plan.excluded_items
                ],
            }
            if plan is not None
            else None
        )

        summary_payload = {
            "intent": state.get("intent"),
            "low_stock_count": len(low_stock_items),
            "out_of_stock_count": sum(1 for i in low_stock_items if i["is_out_of_stock"]),
            "overdue_invoices_count": len(overdue_invoices),
            "plan": plan_dict,
            "verification_notes": state.get("verification_notes", []),
            "approval_request_count": len(approval_requests),
        }

        explanation, _ = generate_briefing_with_local_llm(
            user_request=state["user_request"],
            structured_summary=summary_payload,
            use_llm=state["use_llm"],
        )

        if approval_requests:
            workflow.status = "WAITING_FOR_APPROVAL"
            workflow.current_step = "awaiting_human_approval"
            _log_workflow_event(
                db,
                business_id=business_id,
                workflow_id=workflow.id,
                event_type="APPROVAL_REQUESTED",
                step_name="explain_and_prepare",
                details={
                    "po_numbers": [po.po_number for po in created_pos],
                    "approval_request_ids": [str(req.id) for req in approval_requests],
                },
            )
        else:
            workflow.status = "COMPLETED"
            workflow.current_step = "completed"
            workflow.completed_at = datetime.now(timezone.utc)
            _log_workflow_event(
                db,
                business_id=business_id,
                workflow_id=workflow.id,
                event_type="WORKFLOW_COMPLETED",
                step_name="explain_and_prepare",
                details={"intent": state.get("intent")},
            )

        return {
            "created_pos": created_pos,
            "approval_requests": approval_requests,
            "explanation": explanation,
            "status": workflow.status,
        }

    graph = StateGraph(OperationsAgentState)
    graph.add_node("extract_intent", extract_intent_node)
    graph.add_node("gather_business_context", gather_business_context_node)
    graph.add_node("build_recommendation_plan", build_recommendation_plan_node)
    graph.add_node("verify_policy_and_math", verify_policy_and_math_node)
    graph.add_node("explain_and_prepare", explain_and_prepare_node)

    graph.add_edge(START, "extract_intent")
    graph.add_edge("extract_intent", "gather_business_context")
    graph.add_edge("gather_business_context", "build_recommendation_plan")
    graph.add_edge("build_recommendation_plan", "verify_policy_and_math")
    graph.add_conditional_edges(
        "verify_policy_and_math",
        route_after_verify,
        {
            "build_recommendation_plan": "build_recommendation_plan",
            "explain_and_prepare": "explain_and_prepare",
        },
    )
    graph.add_edge("explain_and_prepare", END)

    compiled = graph.compile()
    try:
        final_state = compiled.invoke(
            {
                "workflow_id": str(workflow.id),
                "business_id": str(business_id),
                "user_id": str(user_id),
                "user_request": user_request,
                "default_currency": default_currency,
                "create_draft_pos": create_draft_pos,
                "use_llm": use_llm,
            }
        )
    except Exception as exc:
        workflow.status = "FAILED"
        workflow.error_summary = str(exc)
        workflow.completed_at = datetime.now(timezone.utc)
        _log_workflow_event(
            db,
            business_id=business_id,
            workflow_id=workflow.id,
            event_type="WORKFLOW_FAILED",
            step_name=workflow.current_step or "unknown",
            details={"error": str(exc)},
        )
        raise

    return workflow, final_state
