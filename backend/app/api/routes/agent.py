from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext, get_business_context
from app.db.session import get_db
from app.schemas.operations import (
    AgentRunRequest,
    AgentRunResponse,
    ApprovalRequestOut,
    BudgetRecommendationPlanOut,
    PurchaseOrderOut,
)
from app.workflows.operations_agent import run_operations_workflow

router = APIRouter(prefix="/api/v1/businesses/{business_id}/agent", tags=["agent"])


@router.post("/run", response_model=AgentRunResponse)
def run_agent(
    payload: AgentRunRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    workflow, state = run_operations_workflow(
        db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        user_request=payload.message,
        default_currency=ctx.business.currency_code,
        create_draft_pos=payload.create_draft_pos,
        use_llm=payload.use_llm,
    )
    db.commit()
    db.refresh(workflow)

    plan = state.get("recommendation_plan")
    plan_out = BudgetRecommendationPlanOut(**asdict(plan)) if plan is not None else None

    return AgentRunResponse(
        workflow_id=workflow.id,
        status=workflow.status,
        intent=state.get("intent", "general_operations_brief"),
        budget_amount=state.get("budget_amount"),
        currency_code=state.get("currency_code", ctx.business.currency_code),
        explanation=state.get("explanation", ""),
        verification_notes=state.get("verification_notes", []),
        recommendation_plan=plan_out,
        created_purchase_orders=[
            PurchaseOrderOut.model_validate(po) for po in state.get("created_pos", [])
        ],
        approval_requests=[
            ApprovalRequestOut.model_validate(req)
            for req in state.get("approval_requests", [])
        ],
        overdue_invoices_count=len(state.get("overdue_invoices", [])),
    )
