from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
import json
from typing import Any, TypedDict
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ApprovalRequest, PurchaseOrder, Supplier, Workflow, WorkflowEvent
from app.services.purchasing_service import BudgetRecommendationPlan
from app.tools.business_tools import (
    tool_compare_suppliers,
    tool_create_draft_pos_for_approval,
    tool_get_inventory_alerts,
    tool_get_overdue_invoices,
    tool_recommend_reorders_within_budget,
)
from app.workflows.llm import (
    extract_intent_with_local_llm,
    generate_briefing_with_local_llm,
    stream_briefing_with_local_llm,
)

# Shared in-memory checkpointer for non-Postgres test runs (SQLite unit tests)
_TEST_MEMORY_SAVER = InMemorySaver()
_POSTGRES_SETUP_DONE = False


@contextmanager
def _get_checkpointer(db: Session):
    """Provide PostgresSaver for PostgreSQL sessions or InMemorySaver for tests."""
    global _POSTGRES_SETUP_DONE
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "postgresql":
        with PostgresSaver.from_conn_string(settings.postgres_conninfo) as saver:
            if not _POSTGRES_SETUP_DONE:
                saver.setup()
                _POSTGRES_SETUP_DONE = True
            yield saver
    else:
        yield _TEST_MEMORY_SAVER


class OperationsAgentState(TypedDict, total=False):
    workflow_id: str
    business_id: str
    user_id: str
    user_request: str
    default_currency: str
    default_budget: str | None
    create_draft_pos: bool
    use_llm: bool
    model_name: str | None

    intent: str
    budget_amount: str | None
    currency_code: str
    prioritize_fast_delivery: bool
    excluded_suppliers: list[str]
    included_suppliers: list[str]
    llm_used_for_intent: bool

    low_stock_items: list[dict[str, Any]]
    overdue_invoices: list[dict[str, Any]]
    demand_warnings: list[str]
    items_missing_suppliers: list[str]
    available_supplier_options: list[dict[str, Any]]
    pending_approvals_count: int
    recommendation_plan_data: dict[str, Any] | None

    verification_passed: bool
    verification_notes: list[str]
    retry_count: int

    created_po_ids: list[str]
    approval_request_ids: list[str]
    explanation: str
    status: str


def _to_json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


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


def _format_plan_summary(plan: BudgetRecommendationPlan | None) -> dict | None:
    if plan is None:
        return None
    return {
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
                "product_name": exc.product_name,
                "reason": exc.reason,
            }
            for exc in plan.excluded_items
        ],
    }


def _build_graph_and_context(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    workflow: Workflow,
    checkpointer: Any,
    thread_id: str,
    artifacts: dict[str, Any],
    emit_status: Any = None,
):
    known_suppliers = list(
        db.scalars(
            select(Supplier.name).where(
                Supplier.business_id == business_id, Supplier.is_active.is_(True)
            )
        ).all()
    )

    def _notify(step: str, label: str) -> None:
        if emit_status is not None:
            emit_status(step, label)

    def extract_intent_node(state: OperationsAgentState) -> OperationsAgentState:
        _notify("extract_intent", "Understanding request & prior thread context...")
        prior_context: dict[str, Any] = {}
        try:
            saved = checkpointer.get({"configurable": {"thread_id": thread_id}})
            if saved and isinstance(saved, dict):
                channel_vals = saved.get("channel_values", {})
                if channel_vals:
                    prior_context = {
                        "intent": channel_vals.get("intent"),
                        "budget_amount": channel_vals.get("budget_amount"),
                        "excluded_suppliers": channel_vals.get("excluded_suppliers"),
                        "included_suppliers": channel_vals.get("included_suppliers"),
                    }
        except Exception:
            prior_context = {}

        extracted, used_llm = extract_intent_with_local_llm(
            state["user_request"],
            default_currency=state["default_currency"],
            default_budget=(
                float(state["default_budget"])
                if state.get("default_budget") is not None
                else None
            ),
            use_llm=state["use_llm"],
            model_name=state.get("model_name"),
            prior_context=prior_context,
            known_supplier_names=known_suppliers,
        )
        budget = (
            Decimal(str(extracted.budget_amount))
            if extracted.budget_amount is not None
            else (
                Decimal(state["default_budget"])
                if state.get("default_budget") is not None
                and extracted.intent == "reorder_recommendation"
                else None
            )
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
                "excluded_suppliers": extracted.excluded_suppliers,
                "included_suppliers": extracted.included_suppliers,
                "llm_used": used_llm,
            },
        )
        return {
            "intent": extracted.intent,
            "budget_amount": str(budget) if budget is not None else None,
            "currency_code": extracted.currency_code,
            "prioritize_fast_delivery": extracted.prioritize_fast_delivery,
            "excluded_suppliers": extracted.excluded_suppliers,
            "included_suppliers": extracted.included_suppliers,
            "llm_used_for_intent": used_llm,
            "retry_count": 0,
            "verification_notes": [],
        }

    def gather_business_context_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        _notify("gather_business_context", "Checking inventory velocity, lead times & invoices...")
        low_stock = tool_get_inventory_alerts(db, business_id)
        overdue = tool_get_overdue_invoices(db, business_id)
        pending_approvals = db.scalars(
            select(ApprovalRequest).where(
                ApprovalRequest.business_id == business_id,
                ApprovalRequest.status == "PENDING",
            )
        ).all()

        demand_warnings: list[str] = []
        items_missing_suppliers: list[str] = []
        available_supplier_options: list[dict[str, Any]] = []
        for item in low_stock:
            offers = tool_compare_suppliers(
                db,
                business_id,
                item["product_id"],
                Decimal(str(item["recommended_reorder_quantity"] or "1")),
            )
            if not offers:
                items_missing_suppliers.append(f"{item['name']} ({item['sku']})")
            else:
                available_supplier_options.append(
                    {
                        "product": f"{item['name']} ({item['sku']})",
                        "available": str(item["available_quantity"]),
                        "reorder_point": str(item["reorder_point"]),
                        "offers": [
                            {
                                "supplier": o["supplier_name"],
                                "unit_price": str(o["unit_price"]),
                                "moq": str(o["minimum_order_quantity"]),
                                "lead_time_days": o["lead_time_days"],
                            }
                            for o in offers[:3]
                        ],
                    }
                )

            days_left = item.get("days_of_stock_left")
            min_lt = item.get("min_lead_time_days")
            if (
                not item.get("is_out_of_stock")
                and days_left is not None
                and min_lt is not None
                and Decimal(str(days_left)) < Decimal(str(min_lt))
            ):
                demand_warnings.append(
                    f"{item['name']} ({item['sku']}) has ~{days_left} days of stock left vs {min_lt}d supplier lead time"
                )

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
                "demand_warnings_count": len(demand_warnings),
            },
        )
        return {
            "low_stock_items": _to_json_safe(low_stock),
            "overdue_invoices": _to_json_safe(overdue),
            "demand_warnings": demand_warnings,
            "items_missing_suppliers": items_missing_suppliers,
            "available_supplier_options": available_supplier_options,
            "pending_approvals_count": len(pending_approvals),
        }

    def build_recommendation_plan_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        if state.get("intent") != "reorder_recommendation":
            artifacts["recommendation_plan"] = None
            return {"recommendation_plan_data": None}

        _notify("build_recommendation_plan", "Optimizing supplier offers within budget...")
        budget_str = state.get("budget_amount") or state.get("default_budget")
        budget = Decimal(budget_str) if budget_str is not None else Decimal("10000.0000")

        plan = tool_recommend_reorders_within_budget(
            db,
            business_id,
            budget,
            prioritize_fast_for_out_of_stock=state.get("prioritize_fast_delivery", True),
            excluded_supplier_names=state.get("excluded_suppliers"),
            included_supplier_names=state.get("included_suppliers"),
        )
        artifacts["recommendation_plan"] = plan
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
        return {"recommendation_plan_data": _to_json_safe(asdict(plan))}

    def verify_policy_and_math_node(
        state: OperationsAgentState,
    ) -> OperationsAgentState:
        _notify("verify_policy_and_math", "Verifying MOQ, pack sizes & budget policy...")
        plan: BudgetRecommendationPlan | None = artifacts.get("recommendation_plan")
        notes = list(state.get("verification_notes", []))
        retry_count = state.get("retry_count", 0)

        if plan is None:
            notes.append("Verified read-only operational check (no purchase orders needed).")
            return {"verification_passed": True, "verification_notes": notes}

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

        urgent_budget_excluded = any(
            "Insufficient remaining budget" in exc.reason for exc in plan.excluded_items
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

        filter_note = ""
        if state.get("excluded_suppliers"):
            filter_note += f" Excluded: {', '.join(state['excluded_suppliers'])}."
        if state.get("included_suppliers"):
            filter_note += f" Restricted to: {', '.join(state['included_suppliers'])}."

        notes.append(
            f"Verified budget ({plan.total_allocated} <= {plan.budget} {plan.currency_code}), "
            f"MOQ, pack sizes, and supplier eligibility.{filter_note}"
        )
        return {"verification_passed": True, "verification_notes": notes}

    def route_after_verify(state: OperationsAgentState) -> str:
        if not state.get("verification_passed", True) and state.get("retry_count", 0) <= 1:
            return "build_recommendation_plan"
        return "prepare_drafts"

    def prepare_drafts_node(state: OperationsAgentState) -> OperationsAgentState:
        plan: BudgetRecommendationPlan | None = artifacts.get("recommendation_plan")
        created_pos: list[PurchaseOrder] = []
        approval_requests: list[ApprovalRequest] = []

        if plan is not None and plan.proposed_orders and state.get("create_draft_pos", True):
            _notify("prepare_drafts", "Creating version-locked draft POs for approval...")
            created_pos, approval_requests = tool_create_draft_pos_for_approval(
                db,
                business_id=business_id,
                user_id=user_id,
                plan=plan,
                workflow_id=workflow.id,
            )

        artifacts["created_pos"] = created_pos
        artifacts["approval_requests"] = approval_requests
        return {
            "created_po_ids": [str(po.id) for po in created_pos],
            "approval_request_ids": [str(req.id) for req in approval_requests],
        }

    graph = StateGraph(OperationsAgentState)
    graph.add_node("extract_intent", extract_intent_node)
    graph.add_node("gather_business_context", gather_business_context_node)
    graph.add_node("build_recommendation_plan", build_recommendation_plan_node)
    graph.add_node("verify_policy_and_math", verify_policy_and_math_node)
    graph.add_node("prepare_drafts", prepare_drafts_node)

    graph.add_edge(START, "extract_intent")
    graph.add_edge("extract_intent", "gather_business_context")
    graph.add_edge("gather_business_context", "build_recommendation_plan")
    graph.add_edge("build_recommendation_plan", "verify_policy_and_math")
    graph.add_conditional_edges(
        "verify_policy_and_math",
        route_after_verify,
        {
            "build_recommendation_plan": "build_recommendation_plan",
            "prepare_drafts": "prepare_drafts",
        },
    )
    graph.add_edge("prepare_drafts", END)
    return graph.compile(checkpointer=checkpointer)


def _finalize_workflow(
    db: Session,
    *,
    business_id: uuid.UUID,
    workflow: Workflow,
    state: dict[str, Any],
    artifacts: dict[str, Any],
    explanation: str,
) -> dict[str, Any]:
    created_pos: list[PurchaseOrder] = artifacts.get("created_pos", [])
    approval_requests: list[ApprovalRequest] = artifacts.get("approval_requests", [])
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

    enriched = dict(state)
    enriched["budget_amount"] = (
        Decimal(state["budget_amount"]) if state.get("budget_amount") is not None else None
    )
    enriched["recommendation_plan"] = artifacts.get("recommendation_plan")
    enriched["created_pos"] = created_pos
    enriched["approval_requests"] = approval_requests
    enriched["explanation"] = explanation
    enriched["status"] = workflow.status
    return enriched


def _build_summary_payload(
    state: OperationsAgentState,
    artifacts: dict[str, Any],
) -> dict[str, Any]:
    low_stock_items = state.get("low_stock_items", [])
    overdue_invoices = state.get("overdue_invoices", [])
    approval_requests = artifacts.get("approval_requests", [])
    missing_suppliers = state.get("items_missing_suppliers", [])
    supplier_options = state.get("available_supplier_options", [])
    pending_existing = state.get("pending_approvals_count", 0)
    currency_code = state.get("currency_code") or state.get("default_currency") or "AED"
    saved_budget = state.get("default_budget")

    next_steps: list[str] = []
    if missing_suppliers:
        next_steps.append(
            f"Add a supplier and unit price offer for {', '.join(missing_suppliers)} in Inventory & Suppliers."
        )
    if supplier_options and not artifacts.get("recommendation_plan"):
        if saved_budget is not None:
            next_steps.append(
                f"Click 'Generate Draft PO' in Inventory & Suppliers or ask me to reorder using your saved {currency_code} {float(saved_budget):,.2f} budget."
            )
        else:
            next_steps.append(
                f"Click 'Generate Draft PO' on an eligible supplier offer in Inventory & Suppliers, or set a Company Budget / include an amount (e.g. 'I have {currency_code} 25,000 for purchasing') to draft purchase orders."
            )
    if pending_existing > 0 and not approval_requests:
        next_steps.append(
            f"Review {pending_existing} pending purchase order(s) in Approvals & POs."
        )
    if overdue_invoices:
        next_steps.append(
            f"Follow up on {len(overdue_invoices)} overdue invoice(s) in Invoices."
        )
    if not next_steps:
        next_steps.append(
            "Operations look clean—add products, suppliers, or sales movements anytime to keep forecasts updated."
        )

    return {
        "intent": state.get("intent"),
        "currency_code": currency_code,
        "saved_purchasing_budget": saved_budget,
        "low_stock_count": len(low_stock_items),
        "out_of_stock_count": sum(1 for i in low_stock_items if i["is_out_of_stock"]),
        "low_stock_labels": [f"{i['name']} ({i['sku']})" for i in low_stock_items],
        "items_missing_suppliers": missing_suppliers,
        "available_supplier_options": supplier_options,
        "demand_warnings": state.get("demand_warnings", []),
        "overdue_invoices_count": len(overdue_invoices),
        "pending_approvals_count": pending_existing,
        "plan": _format_plan_summary(artifacts.get("recommendation_plan")),
        "verification_notes": state.get("verification_notes", []),
        "approval_request_count": len(approval_requests),
        "recommended_next_steps": next_steps,
    }


def run_operations_workflow(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    user_request: str,
    default_currency: str = "AED",
    default_budget: Decimal | None = None,
    create_draft_pos: bool = True,
    use_llm: bool = True,
    thread_id: str | None = None,
    model_name: str | None = None,
) -> tuple[Workflow, dict[str, Any]]:
    """Execute the LangGraph operations orchestrator with checkpointer & verification."""
    resolved_thread = thread_id or f"beelzebub-{uuid.uuid4()}"
    workflow = Workflow(
        business_id=business_id,
        user_id=user_id,
        workflow_type="OPERATIONS_ORCHESTRATION",
        status="RUNNING",
        user_request=user_request,
        current_step="extract_intent",
        thread_id=resolved_thread,
    )
    db.add(workflow)
    db.flush()

    _log_workflow_event(
        db,
        business_id=business_id,
        workflow_id=workflow.id,
        event_type="WORKFLOW_STARTED",
        step_name="extract_intent",
        details={
            "use_llm": use_llm,
            "create_draft_pos": create_draft_pos,
            "thread_id": resolved_thread,
        },
    )

    artifacts: dict[str, Any] = {}
    try:
        with _get_checkpointer(db) as checkpointer:
            compiled = _build_graph_and_context(
                db,
                business_id=business_id,
                user_id=user_id,
                workflow=workflow,
                checkpointer=checkpointer,
                thread_id=resolved_thread,
                artifacts=artifacts,
            )
            final_state = compiled.invoke(
                {
                    "workflow_id": str(workflow.id),
                    "business_id": str(business_id),
                    "user_id": str(user_id),
                    "user_request": user_request,
                    "default_currency": default_currency,
                    "default_budget": (
                        str(default_budget) if default_budget is not None else None
                    ),
                    "create_draft_pos": create_draft_pos,
                    "use_llm": use_llm,
                    "model_name": model_name,
                },
                config={"configurable": {"thread_id": resolved_thread}},
            )

        explanation, _ = generate_briefing_with_local_llm(
            user_request=user_request,
            structured_summary=_build_summary_payload(final_state, artifacts),
            use_llm=use_llm,
            model_name=model_name,
        )
        enriched_state = _finalize_workflow(
            db,
            business_id=business_id,
            workflow=workflow,
            state=final_state,
            artifacts=artifacts,
            explanation=explanation,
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

    return workflow, enriched_state


def stream_operations_workflow(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    user_request: str,
    default_currency: str = "AED",
    default_budget: Decimal | None = None,
    create_draft_pos: bool = True,
    use_llm: bool = True,
    thread_id: str | None = None,
    model_name: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Run LangGraph workflow while yielding live SSE progress and Ollama tokens."""
    resolved_thread = thread_id or f"beelzebub-{uuid.uuid4()}"
    workflow = Workflow(
        business_id=business_id,
        user_id=user_id,
        workflow_type="OPERATIONS_ORCHESTRATION",
        status="RUNNING",
        user_request=user_request,
        current_step="extract_intent",
        thread_id=resolved_thread,
    )
    db.add(workflow)
    db.flush()

    _log_workflow_event(
        db,
        business_id=business_id,
        workflow_id=workflow.id,
        event_type="WORKFLOW_STARTED",
        step_name="extract_intent",
        details={
            "use_llm": use_llm,
            "create_draft_pos": create_draft_pos,
            "thread_id": resolved_thread,
        },
    )

    events_queue: list[dict[str, Any]] = []
    artifacts: dict[str, Any] = {}

    def emit_status(step: str, label: str) -> None:
        events_queue.append({"type": "status", "step": step, "label": label})

    try:
        with _get_checkpointer(db) as checkpointer:
            compiled = _build_graph_and_context(
                db,
                business_id=business_id,
                user_id=user_id,
                workflow=workflow,
                checkpointer=checkpointer,
                thread_id=resolved_thread,
                artifacts=artifacts,
                emit_status=emit_status,
            )
            final_state: OperationsAgentState = {}
            for chunk in compiled.stream(
                {
                    "workflow_id": str(workflow.id),
                    "business_id": str(business_id),
                    "user_id": str(user_id),
                    "user_request": user_request,
                    "default_currency": default_currency,
                    "default_budget": (
                        str(default_budget) if default_budget is not None else None
                    ),
                    "create_draft_pos": create_draft_pos,
                    "use_llm": use_llm,
                    "model_name": model_name,
                },
                config={"configurable": {"thread_id": resolved_thread}},
                stream_mode="values",
            ):
                while events_queue:
                    yield events_queue.pop(0)
                final_state = chunk

            while events_queue:
                yield events_queue.pop(0)

        yield {
            "type": "status",
            "step": "stream_briefing",
            "label": (
                f"Streaming briefing ({model_name or settings.llm_model})..."
                if use_llm
                else "Formatting deterministic summary..."
            ),
        }

        tokens: list[str] = []
        for token in stream_briefing_with_local_llm(
            user_request=user_request,
            structured_summary=_build_summary_payload(final_state, artifacts),
            use_llm=use_llm,
            model_name=model_name,
        ):
            tokens.append(token)
            yield {"type": "token", "token": token}

        explanation = "".join(tokens).strip()
        enriched_state = _finalize_workflow(
            db,
            business_id=business_id,
            workflow=workflow,
            state=final_state,
            artifacts=artifacts,
            explanation=explanation,
        )
        db.commit()
        db.refresh(workflow)

        yield {
            "type": "done",
            "workflow": workflow,
            "state": enriched_state,
            "thread_id": resolved_thread,
            "model_used": model_name or settings.llm_model,
        }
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
        db.commit()
        yield {"type": "error", "detail": str(exc)}
