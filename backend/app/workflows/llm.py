from collections.abc import Iterator
import re
from typing import Literal

import httpx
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
    excluded_suppliers: list[str] = Field(
        default_factory=list,
        description="Supplier names the user explicitly wants to exclude.",
    )
    included_suppliers: list[str] = Field(
        default_factory=list,
        description="Supplier names the user explicitly restricted the plan to.",
    )


def build_local_ollama_chat(model_name: str | None = None) -> ChatOllama:
    """Create a local ChatOllama instance sized for 8 GB RAM laptops."""
    return ChatOllama(
        model=model_name or settings.llm_model,
        base_url=settings.llm_base_url,
        temperature=settings.llm_temperature,
        num_ctx=settings.llm_num_ctx,
        keep_alive="5m",
    )


def list_local_ollama_models() -> list[str]:
    """Query local Ollama /api/tags for non-embedding models with safe fallback."""
    defaults = [settings.llm_model]
    try:
        resp = httpx.get(f"{settings.llm_base_url.rstrip('/')}/api/tags", timeout=1.5)
        resp.raise_for_status()
        models = resp.json().get("models", [])
        names = [
            m["name"]
            for m in models
            if m.get("name")
            and "embed" not in m["name"].lower()
            and "embedding" not in (m.get("details", {}).get("family", "") or "").lower()
        ]
        if settings.llm_model not in names:
            names.insert(0, settings.llm_model)
        return names or defaults
    except Exception:
        return defaults


def _extract_supplier_constraints(
    message: str,
    known_supplier_names: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    lower = message.lower()
    excluded: list[str] = []
    included: list[str] = []

    if known_supplier_names:
        for sup_name in known_supplier_names:
            tokens = [t for t in sup_name.lower().split() if len(t) >= 4]
            matched_alias = sup_name.lower() if sup_name.lower() in lower else next(
                (t for t in tokens if t in lower), None
            )
            if not matched_alias:
                continue
            if re.search(rf"(exclude|without|skip|avoid|not)\s+[^.]*\b{re.escape(matched_alias)}", lower):
                excluded.append(sup_name)
            elif re.search(rf"(only|prefer|use)\s+[^.]*\b{re.escape(matched_alias)}", lower) or re.search(
                rf"\b{re.escape(matched_alias)}[^.]*\bonly\b", lower
            ):
                included.append(sup_name)
    return excluded, included


def fallback_extract_intent(
    message: str,
    default_currency: str = "AED",
    *,
    prior_context: dict | None = None,
    known_supplier_names: list[str] | None = None,
) -> IntentExtraction:
    """Deterministic regex/keyword extractor with multi-turn prior-state carry-over."""
    lower = message.lower()
    prior = prior_context or {}

    budget_val: float | None = None
    currency_pattern = rf"(?:{re.escape(default_currency.lower())}|aed|usd|eur|inr|gbp|sar|budget(?:\s+(?:of|to))?)"
    match = re.search(
        rf"{currency_pattern}\s*[:\-]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        lower,
    )
    if not match:
        match = re.search(
            rf"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:{re.escape(default_currency.lower())}|aed|usd|eur|inr|gbp|sar)",
            lower,
        )
    if match:
        budget_val = float(match.group(1).replace(",", ""))

    excluded, included = _extract_supplier_constraints(message, known_supplier_names)

    is_followup_refinement = bool(
        excluded
        or included
        or any(k in lower for k in ("instead", "re-run", "rerun", "actually", "adjust", "reset suppliers"))
    )

    if any(k in lower for k in ("reorder", "purchase", "buy", "supplier", "budget")) or is_followup_refinement:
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
        intent = prior.get("intent") or "general_operations_brief"

    if budget_val is None and intent == "reorder_recommendation" and prior.get("budget_amount") is not None:
        budget_val = float(prior["budget_amount"])

    if "reset suppliers" in lower or "all suppliers" in lower:
        excluded = []
        included = []
    elif is_followup_refinement:
        if not excluded and prior.get("excluded_suppliers") and not included:
            excluded = list(prior["excluded_suppliers"])
        if not included and prior.get("included_suppliers") and not excluded:
            included = list(prior["included_suppliers"])

    prioritize_fast = not any(
        k in lower for k in ("cheapest", "lowest cost", "save money")
    )

    return IntentExtraction(
        intent=intent,
        budget_amount=budget_val,
        currency_code=default_currency,
        prioritize_fast_delivery=prioritize_fast,
        excluded_suppliers=excluded,
        included_suppliers=included,
    )


def extract_intent_with_local_llm(
    message: str,
    default_currency: str = "AED",
    *,
    default_budget: float | None = None,
    use_llm: bool = True,
    model_name: str | None = None,
    prior_context: dict | None = None,
    known_supplier_names: list[str] | None = None,
) -> tuple[IntentExtraction, bool]:
    """Extract structured intent using local Ollama with deterministic fallback."""
    fallback = fallback_extract_intent(
        message,
        default_currency=default_currency,
        prior_context=prior_context,
        known_supplier_names=known_supplier_names,
    )
    if fallback.budget_amount is None and fallback.intent == "reorder_recommendation" and default_budget is not None:
        fallback.budget_amount = default_budget
    if not use_llm:
        return fallback, False

    try:
        llm = build_local_ollama_chat(model_name).with_structured_output(IntentExtraction)
        prior_hint = (
            f"Prior thread context: budget={prior_context.get('budget_amount')}, "
            f"excluded_suppliers={prior_context.get('excluded_suppliers')}, "
            f"included_suppliers={prior_context.get('included_suppliers')}.\n"
            if prior_context
            else ""
        )
        budget_hint = (
            f"Saved company purchasing budget: {default_currency} {default_budget:.2f} "
            "(use this when the user requests a reorder without naming a specific budget amount).\n"
            if default_budget is not None
            else ""
        )
        prompt = (
            "Extract the business operations intent, numeric budget, and any excluded/included "
            f"supplier names from this request. Default currency is {default_currency}.\n"
            f"{budget_hint}"
            f"{prior_hint}"
            f"Known suppliers: {known_supplier_names or []}\n"
            f"User request: {message}"
        )
        parsed = llm.invoke(prompt)
        if not isinstance(parsed, IntentExtraction):
            return fallback, False
        if parsed.budget_amount is None and fallback.budget_amount is not None:
            parsed.budget_amount = fallback.budget_amount
        if not parsed.excluded_suppliers and fallback.excluded_suppliers:
            parsed.excluded_suppliers = fallback.excluded_suppliers
        if not parsed.included_suppliers and fallback.included_suppliers:
            parsed.included_suppliers = fallback.included_suppliers
        if not parsed.currency_code:
            parsed.currency_code = default_currency
        return parsed, True
    except Exception:
        return fallback, False


def _briefing_prompt(user_request: str, structured_summary: dict) -> str:
    currency = structured_summary.get("currency_code") or "AED"
    verified_bullets = _deterministic_briefing(structured_summary)
    return (
        "You are Beelzebub, a clear and practical business operations assistant speaking to the business owner.\n"
        "Present the verified facts below as clean, readable bullet points starting with `- Label: ...`.\n"
        "Rules:\n"
        "- Keep EVERY product name, SKU, supplier name, price, MOQ, lead time, and count EXACTLY as stated.\n"
        f"- Format money clearly with {currency}.\n"
        "- Keep it concise (4-6 bullets total), friendly, and plain English.\n"
        "- Do NOT wrap headings in extra asterisks (`****` or `***`) and do NOT invent any extra items or prices.\n\n"
        f"Owner question: {user_request}\n\n"
        f"Verified facts:\n{verified_bullets}"
    )


def generate_briefing_with_local_llm(
    *,
    user_request: str,
    structured_summary: dict,
    use_llm: bool = True,
    model_name: str | None = None,
) -> tuple[str, bool]:
    """Generate a concise business briefing from verified Python numbers."""
    fallback = _deterministic_briefing(structured_summary)
    if not use_llm:
        return fallback, False

    try:
        llm = build_local_ollama_chat(model_name)
        response = llm.invoke(_briefing_prompt(user_request, structured_summary))
        text = (getattr(response, "content", "") or "").strip()
        return (text, True) if text else (fallback, False)
    except Exception:
        return fallback, False


def stream_briefing_with_local_llm(
    *,
    user_request: str,
    structured_summary: dict,
    use_llm: bool = True,
    model_name: str | None = None,
) -> Iterator[str]:
    """Stream executive briefing tokens from local Ollama with deterministic fallback."""
    fallback = _deterministic_briefing(structured_summary)
    if not use_llm:
        yield fallback
        return

    try:
        llm = build_local_ollama_chat(model_name)
        emitted = False
        for chunk in llm.stream(_briefing_prompt(user_request, structured_summary)):
            token = getattr(chunk, "content", "") or ""
            if token:
                emitted = True
                yield token
        if not emitted:
            yield fallback
    except Exception:
        yield fallback


def _deterministic_briefing(summary: dict) -> str:
    parts: list[str] = []
    low_count = summary.get("low_stock_count", 0)
    oos_count = summary.get("out_of_stock_count", 0)
    low_names = summary.get("low_stock_labels", [])
    missing_sup = summary.get("items_missing_suppliers", [])
    next_steps = summary.get("recommended_next_steps", [])

    if low_count == 0:
        parts.append("- **Inventory:** All active products are currently at healthy stock levels.")
    else:
        names_text = f" ({', '.join(low_names[:4])})" if low_names else ""
        parts.append(
            f"- **Inventory Attention:** {low_count} product(s) need restocking{names_text}, with {oos_count} currently out of stock."
        )

    if missing_sup:
        parts.append(
            f"- **Missing Suppliers:** {', '.join(missing_sup)} have no active supplier offer yet—add a supplier & price offer in **Inventory & Suppliers** so Beelzebub can include them in purchase plans."
        )

    supplier_options = summary.get("available_supplier_options", [])
    saved_budget = summary.get("saved_purchasing_budget")
    currency_code = summary.get("currency_code") or "AED"

    if supplier_options and not summary.get("plan"):
        option_summaries = []
        for entry in supplier_options:
            offer_bits = ", ".join(
                f"{o['supplier']} ({currency_code} {float(o['unit_price']):,.2f}, MOQ {o['moq']}, {o['lead_time_days']}d lead)"
                for o in entry.get("offers", [])
            )
            option_summaries.append(f"{entry['product']}: {offer_bits}")
        parts.append(
            f"- **Supplier Offers Available:** {'; '.join(option_summaries)}."
        )

    demand_warnings = summary.get("demand_warnings", [])
    if demand_warnings:
        parts.append(f"- **Demand & Lead-Time Alert:** {'; '.join(demand_warnings)}.")

    plan = summary.get("plan")
    if plan:
        currency = plan["currency_code"]
        order_summaries = []
        for po in plan.get("proposed_orders", []):
            line_desc = ", ".join(
                f"{line['qty']}x {line['sku']} @ {currency} {float(line['unit_price']):,.2f}"
                for line in po.get("lines", [])
            )
            order_summaries.append(
                f"{po['supplier']} ({currency} {float(po['total_amount']):,.2f}, {po['max_lead_time_days']}d lead: {line_desc})"
            )
        orders_detail = f" — Chosen supplier(s): {'; '.join(order_summaries)}" if order_summaries else ""
        parts.append(
            f"- **Budget Plan:** Allocated {currency} {float(plan['total_allocated']):,.2f} of "
            f"{currency} {float(plan['budget']):,.2f} across {len(plan['proposed_orders'])} supplier draft(s) "
            f"(remaining: {currency} {float(plan['remaining_budget']):,.2f}){orders_detail}."
        )
        if plan["excluded_items"]:
            excluded_labels = ", ".join(
                f"{item['product_name']} ({item['sku']})" for item in plan["excluded_items"]
            )
            parts.append(f"- **Excluded Items:** {excluded_labels}.")
    elif saved_budget is not None:
        parts.append(
            f"- **Available Purchasing Budget:** {currency_code} {float(saved_budget):,.2f} is saved for this business."
        )

    overdue_count = summary.get("overdue_invoices_count", 0)
    if overdue_count:
        parts.append(
            f"- **Receivables Alert:** {overdue_count} overdue customer invoice(s) need follow-up in **Invoices**."
        )

    if summary.get("approval_request_count", 0) > 0:
        parts.append(
            f"- **Next Step:** Open **Approvals & POs** to review and approve {summary['approval_request_count']} draft purchase order(s)."
        )
    elif next_steps:
        parts.append(f"- **What To Do Next:** {' '.join(next_steps)}")

    return "\n".join(parts)
