import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Business, Customer, Invoice, InvoicePayment
from app.services.inventory_service import BusinessRuleError, NotFoundError


@dataclass(frozen=True)
class InvoiceSummary:
    invoice_id: uuid.UUID
    invoice_number: str
    customer_id: uuid.UUID
    customer_name: str
    invoice_date: date
    due_date: date
    currency_code: str
    total_amount: Decimal
    paid_amount: Decimal
    outstanding_balance: Decimal
    status: str
    is_overdue: bool
    days_overdue: int


def _business_local_today(business: Business) -> date:
    return datetime.now(ZoneInfo(business.timezone)).date()


def get_invoice_summary(
    db: Session,
    business_id: uuid.UUID,
    invoice_id: uuid.UUID,
    *,
    as_of_date: date | None = None,
) -> InvoiceSummary:
    """Compute paid amount, outstanding balance, and overdue status for an invoice."""
    row = db.execute(
        select(Invoice, Customer, Business)
        .join(
            Customer,
            (Customer.id == Invoice.customer_id)
            & (Customer.business_id == Invoice.business_id),
        )
        .join(Business, Business.id == Invoice.business_id)
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    ).first()
    if row is None:
        raise NotFoundError(f"Invoice {invoice_id} not found.")

    invoice, customer, business = row
    paid = db.scalar(
        select(func.coalesce(func.sum(InvoicePayment.amount), 0)).where(
            InvoicePayment.business_id == business_id,
            InvoicePayment.invoice_id == invoice.id,
        )
    )
    paid_amount = Decimal(paid or 0)
    outstanding = max(Decimal("0"), invoice.total_amount - paid_amount)
    today = as_of_date or _business_local_today(business)
    is_overdue = invoice.status != "CANCELLED" and outstanding > 0 and invoice.due_date < today
    days_overdue = (today - invoice.due_date).days if is_overdue else 0

    return InvoiceSummary(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        customer_id=customer.id,
        customer_name=customer.name,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        currency_code=invoice.currency_code,
        total_amount=invoice.total_amount,
        paid_amount=paid_amount,
        outstanding_balance=outstanding,
        status=invoice.status,
        is_overdue=is_overdue,
        days_overdue=days_overdue,
    )


def list_invoices(
    db: Session,
    business_id: uuid.UUID,
    *,
    as_of_date: date | None = None,
) -> list[InvoiceSummary]:
    """List all invoices for a business with computed paid/outstanding/overdue fields."""
    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    today = as_of_date or _business_local_today(business)
    invoices = db.scalars(
        select(Invoice)
        .where(Invoice.business_id == business_id)
        .order_by(Invoice.due_date.asc())
    ).all()
    return [
        get_invoice_summary(db, business_id, inv.id, as_of_date=today)
        for inv in invoices
    ]


def list_overdue_invoices(
    db: Session,
    business_id: uuid.UUID,
    *,
    as_of_date: date | None = None,
) -> list[InvoiceSummary]:
    """List all unpaid/partially paid invoices past due date in the business timezone."""
    business = db.scalar(select(Business).where(Business.id == business_id))
    if business is None:
        raise NotFoundError(f"Business {business_id} not found.")

    today = as_of_date or _business_local_today(business)
    invoices = db.scalars(
        select(Invoice)
        .where(
            Invoice.business_id == business_id,
            Invoice.status.in_(["ISSUED", "PARTIALLY_PAID"]),
            Invoice.due_date < today,
        )
        .order_by(Invoice.due_date.asc())
    ).all()

    summaries: list[InvoiceSummary] = []
    for inv in invoices:
        summary = get_invoice_summary(db, business_id, inv.id, as_of_date=today)
        if summary.is_overdue:
            summaries.append(summary)
    return summaries


def record_invoice_payment(
    db: Session,
    *,
    business_id: uuid.UUID,
    invoice_id: uuid.UUID,
    amount: Decimal,
    payment_date: date,
    recorded_by: uuid.UUID | None = None,
    reference: str | None = None,
) -> InvoicePayment:
    """Lock the invoice, validate remaining balance, record payment, and update status."""
    if amount <= 0:
        raise BusinessRuleError("Payment amount must be positive.")

    invoice = db.scalar(
        select(Invoice)
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
        .with_for_update()
    )
    if invoice is None:
        raise NotFoundError(f"Invoice {invoice_id} not found.")
    if invoice.status == "CANCELLED":
        raise BusinessRuleError("Cannot record payment for a cancelled invoice.")

    already_paid = Decimal(
        db.scalar(
            select(func.coalesce(func.sum(InvoicePayment.amount), 0)).where(
                InvoicePayment.business_id == business_id,
                InvoicePayment.invoice_id == invoice.id,
            )
        )
        or 0
    )
    outstanding = invoice.total_amount - already_paid
    if amount > outstanding:
        raise BusinessRuleError(
            f"Payment {amount} exceeds remaining balance {outstanding}."
        )

    payment = InvoicePayment(
        business_id=business_id,
        invoice_id=invoice.id,
        amount=amount,
        payment_date=payment_date,
        reference=reference,
        recorded_by=recorded_by,
    )
    db.add(payment)

    previous_status = invoice.status
    new_paid = already_paid + amount
    invoice.status = "PAID" if new_paid == invoice.total_amount else "PARTIALLY_PAID"
    db.flush()

    db.add(
        AuditLog(
            business_id=business_id,
            actor_user_id=recorded_by,
            actor_type="USER" if recorded_by else "SYSTEM",
            action="INVOICE_PAYMENT_RECORDED",
            entity_type="invoice",
            entity_id=invoice.id,
            previous_state={"status": previous_status, "paid_amount": str(already_paid)},
            new_state={
                "status": invoice.status,
                "paid_amount": str(new_paid),
                "payment_id": str(payment.id),
            },
        )
    )
    db.flush()
    return payment
