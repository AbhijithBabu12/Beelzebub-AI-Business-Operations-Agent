from dataclasses import asdict
import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext, get_business_context
from app.core.config import settings
from app.db.session import get_db
from app.schemas.operations import (
    AgentRunRequest,
    AgentRunResponse,
    ApprovalRequestOut,
    BudgetRecommendationPlanOut,
    PurchaseOrderOut,
)
from app.workflows.llm import list_local_ollama_models
from app.workflows.operations_agent import (
    run_operations_workflow,
    stream_operations_workflow,
)

router = APIRouter(prefix="/api/v1/businesses/{business_id}/agent", tags=["agent"])


def _build_agent_response(
    *,
    workflow,
    state,
    default_currency: str,
    model_used: str,
) -> AgentRunResponse:
    plan = state.get("recommendation_plan")
    plan_out = BudgetRecommendationPlanOut(**asdict(plan)) if plan is not None else None

    return AgentRunResponse(
        workflow_id=workflow.id,
        thread_id=workflow.thread_id or str(workflow.id),
        status=workflow.status,
        intent=state.get("intent", "general_operations_brief"),
        model_used=model_used,
        budget_amount=state.get("budget_amount"),
        currency_code=state.get("currency_code", default_currency),
        explanation=state.get("explanation", ""),
        verification_notes=state.get("verification_notes", []),
        demand_warnings=state.get("demand_warnings", []),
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


@router.get("/models")
def get_available_models(
    _ctx: BusinessContext = Depends(get_business_context),
) -> dict:
    return {
        "default_model": settings.llm_model,
        "models": list_local_ollama_models(),
    }


@router.post("/run", response_model=AgentRunResponse)
def run_agent(
    payload: AgentRunRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    resolved_budget = (
        payload.purchasing_budget
        if payload.purchasing_budget is not None
        else ctx.business.purchasing_budget
    )
    workflow, state = run_operations_workflow(
        db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        user_request=payload.message,
        default_currency=ctx.business.currency_code,
        default_budget=resolved_budget,
        create_draft_pos=payload.create_draft_pos,
        use_llm=payload.use_llm,
        thread_id=payload.thread_id,
        model_name=payload.model_name,
    )
    db.commit()
    db.refresh(workflow)

    return _build_agent_response(
        workflow=workflow,
        state=state,
        default_currency=ctx.business.currency_code,
        model_used=payload.model_name or settings.llm_model,
    )


@router.post("/stream")
def stream_agent(
    payload: AgentRunRequest,
    ctx: BusinessContext = Depends(get_business_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    resolved_budget = (
        payload.purchasing_budget
        if payload.purchasing_budget is not None
        else ctx.business.purchasing_budget
    )

    def event_stream():
        for evt in stream_operations_workflow(
            db,
            business_id=ctx.business.id,
            user_id=ctx.user.id,
            user_request=payload.message,
            default_currency=ctx.business.currency_code,
            default_budget=resolved_budget,
            create_draft_pos=payload.create_draft_pos,
            use_llm=payload.use_llm,
            thread_id=payload.thread_id,
            model_name=payload.model_name,
        ):
            if evt["type"] == "done":
                response_obj = _build_agent_response(
                    workflow=evt["workflow"],
                    state=evt["state"],
                    default_currency=ctx.business.currency_code,
                    model_used=evt["model_used"],
                )
                yield f"data: {json.dumps({'type': 'result', 'data': response_obj.model_dump(mode='json')})}\n\n"
            else:
                yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
