from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=2, max_length=150)
    business_name: str = Field(..., min_length=2, max_length=150)
    industry: str | None = "Retail & Distribution"
    currency_code: str = Field(default="AED", min_length=3, max_length=3)
    timezone: str = "Asia/Dubai"
    purchasing_budget: Decimal | None = Field(default=None, ge=0)


class CreateBusinessRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    industry: str | None = "Retail & Distribution"
    currency_code: str = Field(default="AED", min_length=3, max_length=3)
    timezone: str = "Asia/Dubai"
    purchasing_budget: Decimal | None = Field(default=None, ge=0)


class UpdateBusinessBudgetRequest(BaseModel):
    purchasing_budget: Decimal | None = Field(default=None, ge=0)


class InviteMemberRequest(BaseModel):
    email: str
    full_name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(default="STAFF", pattern="^(ADMIN|MANAGER|STAFF)$")
    password: str | None = Field(default=None, min_length=6)


class BusinessMemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class BusinessSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    industry: str | None
    currency_code: str
    timezone: str
    purchasing_budget: Decimal | None = None
    role: str


class UserMeResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    businesses: list[BusinessSummary]


class LowStockItemOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    name: str
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    available_quantity: Decimal
    reorder_point: Decimal
    target_stock_quantity: Decimal
    recommended_reorder_quantity: Decimal
    is_out_of_stock: bool
    avg_daily_sales: Decimal = Decimal("0")
    days_of_stock_left: Decimal | None = None
    min_lead_time_days: int | None = None
    demand_risk: str = "LOW_STOCK"


class StockMovementRequest(BaseModel):
    product_id: uuid.UUID
    location_id: uuid.UUID
    movement_type: str
    quantity_change: Decimal
    notes: str | None = None


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    location_id: uuid.UUID
    movement_type: str
    quantity_change: Decimal
    created_at: datetime


class ProductCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None


class CreateCategoryRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None


class CreateProductRequest(BaseModel):
    sku: str = Field(..., min_length=1, max_length=80)
    name: str = Field(..., min_length=1, max_length=150)
    category_id: uuid.UUID | None = None
    unit: str = Field(default="unit", max_length=30)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    reorder_point: Decimal = Field(default=Decimal("0"), ge=0)
    target_stock_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    initial_stock: Decimal = Field(default=Decimal("0"), ge=0)
    location_id: uuid.UUID | None = None


class UpdateProductRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    category_id: uuid.UUID | None = None
    unit_cost: Decimal | None = Field(default=None, ge=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    reorder_point: Decimal | None = Field(default=None, ge=0)
    target_stock_quantity: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class CreateSupplierRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    email: str | None = None
    phone: str | None = None
    address: str | None = None


class UpsertSupplierOfferRequest(BaseModel):
    supplier_id: uuid.UUID
    product_id: uuid.UUID
    supplier_sku: str | None = None
    unit_price: Decimal = Field(..., ge=0)
    minimum_order_quantity: Decimal = Field(default=Decimal("1"), gt=0)
    pack_size: Decimal = Field(default=Decimal("1"), gt=0)
    lead_time_days: int = Field(default=3, ge=0)
    availability_status: str = Field(
        default="AVAILABLE",
        pattern="^(AVAILABLE|LIMITED|UNAVAILABLE|DISCONTINUED)$",
    )


class SupplierOfferOut(BaseModel):
    supplier_product_id: uuid.UUID
    supplier_id: uuid.UUID
    supplier_name: str
    unit_price: Decimal
    minimum_order_quantity: Decimal
    pack_size: Decimal
    lead_time_days: int
    availability_status: str
    order_quantity: Decimal
    estimated_subtotal: Decimal
    is_preferred_supplier: bool


class ReorderRecommendationRequest(BaseModel):
    budget: Decimal = Field(..., ge=0)
    prioritize_fast_for_out_of_stock: bool = True


class RecommendedLineOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    supplier_id: uuid.UUID
    supplier_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    line_tax: Decimal
    line_total: Decimal
    lead_time_days: int
    is_out_of_stock: bool
    note: str | None = None


class ProposedPurchaseOrderOut(BaseModel):
    supplier_id: uuid.UUID
    supplier_name: str
    currency_code: str
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    max_lead_time_days: int
    lines: list[RecommendedLineOut]


class ExcludedRecommendationOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    desired_quantity: Decimal
    reason: str


class BudgetRecommendationPlanOut(BaseModel):
    currency_code: str
    budget: Decimal
    total_allocated: Decimal
    remaining_budget: Decimal
    proposed_orders: list[ProposedPurchaseOrderOut]
    excluded_items: list[ExcludedRecommendationOut]


class CreatePurchaseOrderItemIn(BaseModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0)
    tax_rate: Decimal = Field(default=Decimal("0.0500"), ge=0)


class CreatePurchaseOrderRequest(BaseModel):
    supplier_id: uuid.UUID
    items: list[CreatePurchaseOrderItemIn] = Field(..., min_length=1)
    notes: str | None = None
    idempotency_key: str | None = None


class UpdatePurchaseOrderRequest(BaseModel):
    items: list[CreatePurchaseOrderItemIn] = Field(..., min_length=1)
    notes: str | None = None


class QuickDraftPORequest(BaseModel):
    supplier_id: uuid.UUID


class PurchaseOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    supplier_id: uuid.UUID
    po_number: str
    status: str
    version: int
    currency_code: str
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    notes: str | None
    created_at: datetime


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    purchase_order_id: uuid.UUID
    purchase_order_version: int
    content_hash: str
    status: str
    requested_at: datetime
    resolved_at: datetime | None


class QuickDraftPOResponse(BaseModel):
    purchase_order: PurchaseOrderOut
    approval_request: ApprovalRequestOut
    message: str


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(APPROVED|REJECTED)$")
    comments: str | None = None


class ApprovalDecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    approval_request_id: uuid.UUID
    decided_by: uuid.UUID
    decision: str
    comments: str | None
    decided_at: datetime


class ExecutePurchaseOrderRequest(BaseModel):
    location_id: uuid.UUID | None = None
    receive_stock: bool = False


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_code: str
    name: str
    email: str | None
    phone: str | None
    billing_address: str | None
    is_active: bool


class CreateCustomerRequest(BaseModel):
    customer_code: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=2, max_length=200)
    email: str | None = None
    phone: str | None = None
    billing_address: str | None = None


class CreateInvoiceRequest(BaseModel):
    customer_id: uuid.UUID
    invoice_number: str = Field(..., min_length=1, max_length=100)
    invoice_date: date
    due_date: date
    total_amount: Decimal = Field(..., ge=0)


class InvoiceSummaryOut(BaseModel):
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


class RecordInvoicePaymentRequest(BaseModel):
    amount: Decimal = Field(..., gt=0)
    payment_date: date
    reference: str | None = None


class AgentRunRequest(BaseModel):
    message: str = Field(..., min_length=3, max_length=2000)
    create_draft_pos: bool = True
    use_llm: bool = True
    thread_id: str | None = None
    model_name: str | None = None
    purchasing_budget: Decimal | None = Field(default=None, ge=0)


class AgentRunResponse(BaseModel):
    workflow_id: uuid.UUID
    thread_id: str
    status: str
    intent: str
    model_used: str
    budget_amount: Decimal | None
    currency_code: str
    explanation: str
    verification_notes: list[str]
    demand_warnings: list[str] = []
    recommendation_plan: BudgetRecommendationPlanOut | None = None
    created_purchase_orders: list[PurchaseOrderOut] = []
    approval_requests: list[ApprovalRequestOut] = []
    overdue_invoices_count: int = 0


class OverviewOut(BaseModel):
    business_id: uuid.UUID
    business_name: str
    currency_code: str
    purchasing_budget: Decimal | None = None
    total_products: int
    low_stock_count: int
    out_of_stock_count: int
    active_suppliers_count: int
    pending_approvals_count: int
    overdue_invoices_count: int
    overdue_balance_total: Decimal
    default_location_id: uuid.UUID | None = None


class InventoryProductOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    name: str
    category_name: str | None
    unit: str
    unit_cost: Decimal | None
    selling_price: Decimal | None
    on_hand_quantity: Decimal
    reserved_quantity: Decimal
    available_quantity: Decimal
    reorder_point: Decimal
    target_stock_quantity: Decimal
    is_low_stock: bool
    is_out_of_stock: bool
    avg_daily_sales: Decimal = Decimal("0")
    days_of_stock_left: Decimal | None = None
    min_lead_time_days: int | None = None
    demand_risk: str = "HEALTHY"


class SupplierSummaryOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    is_active: bool
    offered_products_count: int
    min_lead_time_days: int | None
    avg_unit_price: Decimal | None


class PurchaseOrderDetailOut(BaseModel):
    id: uuid.UUID
    po_number: str
    supplier_id: uuid.UUID
    supplier_name: str
    status: str
    version: int
    currency_code: str
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    notes: str | None
    created_at: datetime


class PendingApprovalItemOut(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class PurchaseOrderWithItemsOut(PurchaseOrderDetailOut):
    items: list[PendingApprovalItemOut]


class PendingApprovalDetailOut(BaseModel):
    id: uuid.UUID
    purchase_order_id: uuid.UUID
    purchase_order_version: int
    content_hash: str
    status: str
    requested_at: datetime
    po_number: str
    supplier_name: str
    currency_code: str
    total_amount: Decimal
    items: list[PendingApprovalItemOut]


class WorkflowSummaryOut(BaseModel):
    id: uuid.UUID
    workflow_type: str
    status: str
    user_request: str
    current_step: str | None
    thread_id: str | None = None
    started_at: datetime
    completed_at: datetime | None
    events_count: int


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_type: str
    action: str
    entity_type: str
    entity_id: uuid.UUID
    new_state: dict | None
    created_at: datetime
