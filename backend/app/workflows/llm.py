from decimal import Decimal
import re
from typing import Literal

from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from app.core.config import settings


class IntentExtraction(BaseModel):
    intent: Literal[
        "reorder_recommendation",
        "inventory_check",
        "overdue_invoices",
        "general_operations_brief",
    ] = Field(description="Primary operational goal requested by the user.")
    budget_amount: float | None = Field(
        default=None,
        description="Numeric purchasing budget mentioned in the request, if any.",
    )
    currency_code: str = Field(
        default="AED",
        description="3-letter currency code such as AED or USD.",
    )
    prioritize_fast_delivery: bool = Field(
        default=True,
        description="Whether urgent/out-of-stock items should favor faster lead time.",
    )


def build_local_ollama_chat() -> ChatOllama:
    """Create a local ChatOllama instance sized for 8 GB RAM laptops."""
    return ChatOllama(
        model=settings.llm_model,
        base_url=settings.llm_base_url,
        temperature=settings.llm_temperature,
        num_ctx=settings.llm_num_ctx,
        keep_alive="5m",
    )


def fallback_extract_intent(message: str, default_currency: str = "AED") -> IntentExtraction:
    """Deterministic regex/keyword fallback when local LLM is offline or malformed."""
    lower = message.lower()

    budget_val: float | None = None
    match = re.search(
        r"(?:aed|usd|eur|budget(?:\s+of)?)\s*[:\-]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        lower,
    )
    if not match:
        match = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:aed|usd|eur)", lower)
    if match:
        budget_val = float(match.group(1).replace(",", ""))

    if any(k in lower for k in ("reorder", "purchase", "buy", "supplier", "budget")):
        intent: Literal[
            "reorder_recommendation",
            "inventory_check",
            "overdue_invoices",
            "general_operations_brief",
        ] = "reorder_recommendation"
    elif any(k in lower for k in ("invoice", "overdue", "payment", "receivable")):
        intent = "overdue_invoices"
    elif any(k in lower for k in ("inventory", "stock", "low stock")):
        intent = "inventory_check"
    else:
        intent = "general_operations_brief"

    prioritize_fast = not any(
        k in lower for k in ("cheapest", "lowest cost", "save money")
    )

    return IntentExtraction(
        intent=intent,
        budget_amount=budget_val,
        currency_code=default_currency,
        prioritize_fast_delivery=prioritize_fast,
    )


def extract_intent_with_local_llm(
    message: str,
    default_currency: str = "AED",
    *,
    use_llm: bool = True,
) -> tuple[IntentExtraction, bool]:
    """Extract structured intent using local Ollama with deterministic fallback."""
    fallback = fallback_extract_intent(message, default_currency=default_currency)
    if not use_llm:
        return fallback, False

    try:
        llm = build_local_ollama_chat().with_structured_output(IntentExtraction)
        prompt = (
            "Extract the business operations intent and numeric budget from this request. "
            f"Default currency is {default_currency}.\n"
            f"User request: {message}"
        )
        parsed = llm.invoke(prompt)
        if not isinstance(parsed, IntentExtraction):
            return fallback, False
        # Preserve regex-detected budget if small 1.5B model dropped the number
        if parsed.budget_amount is None and fallback.budget_amount is not None:
            parsed.budget_amount = fallback.budget_amount
        if not parsed.currency_code:
            parsed.currency_code = default_currency
        return parsed, True
    except Exception:
        return fallback, False


def generate_briefing_with_local_llm(
    *,
    user_request: str,
    structured_summary: dict,
    use_llm: bool = True,
) -> tuple[str, bool]:
    """Generate a concise business briefing from verified Python numbers."""
    fallback = _deterministic_briefing(structured_summary)
    if not use_llm:
        return fallback, False

    try:
        llm = build_local_ollama_chat()
        prompt = (
            "You are Beelzebub, an executive business operations assistant. "
            "Write a short, crisp 3-5 bullet summary using ONLY the verified numbers below. "
            "Format currency to 2 decimal places (e.g. AED 9,631.13). "
            "Focus on key decisions, lead-time vs price trade-offs, excluded items, "
            "overdue invoice cash-flow alerts, and remind the owner that draft POs await approval. "
            "Do NOT list every line item or invent any numbers.\n\n"
            f"Owner request: {user_request}\n"
            f"Verified operational data: {structured_summary}"
        )
        response = llm.invoke(prompt)
        text = getattr(response, "content", "") or ""
        text = text.strip()
        return (text, True) if text else (fallback, False)
    except Exception:
        return fallback, False


def _deterministic_briefing(summary: dict) -> str:
    parts: list[str] = []
    low_count = summary.get("low_stock_count", 0)
    oos_count = summary.get("out_of_stock_count", 0)
    parts.append(
        f"Inventory check: {low_count} product(s) at or below reorder point ({oos_count} out of stock)."
    )

    plan = summary.get("plan")
    if plan:
        currency = plan["currency_code"]
        parts.append(
            f"Budget allocation: {plan['total_allocated']} {currency} allocated out of "
            f"{plan['budget']} {currency} across {len(plan['proposed_orders'])} supplier draft(s) "
            f"(remaining: {plan['remaining_budget']} {currency})."
        )
        if plan["excluded_items"]:
            excluded_skus = ", ".join(item["sku"] for item in plan["excluded_items"])
            parts.append(f"Excluded items: {excluded_skus}.")

    overdue_count = summary.get("overdue_invoices_count", 0)
    if overdue_count:
        parts.append(f"Finance alert: {overdue_count} overdue customer invoice(s) need follow-up.")

    if summary.get("approval_request_count", 0) > 0:
        parts.append(
            f"Prepared {summary['approval_request_count']} purchase order draft(s) in PENDING_APPROVAL."
        )
    return " ".join(parts)
