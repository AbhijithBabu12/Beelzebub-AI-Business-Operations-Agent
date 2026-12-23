export interface BusinessSummary {
  id: string;
  name: string;
  industry: string | null;
  currency_code: string;
  timezone: string;
  role: string;
}

export interface UserMe {
  id: string;
  email: string;
  full_name: string;
  businesses: BusinessSummary[];
}

export interface Overview {
  business_id: string;
  business_name: string;
  currency_code: string;
  total_products: number;
  low_stock_count: number;
  out_of_stock_count: number;
  active_suppliers_count: number;
  pending_approvals_count: number;
  overdue_invoices_count: number;
  overdue_balance_total: string;
  default_location_id: string | null;
}

export interface InventoryProduct {
  product_id: string;
  sku: string;
  name: string;
  category_name: string | null;
  unit: string;
  unit_cost: string | null;
  selling_price: string | null;
  on_hand_quantity: string;
  reserved_quantity: string;
  available_quantity: string;
  reorder_point: string;
  target_stock_quantity: string;
  is_low_stock: boolean;
  is_out_of_stock: boolean;
}

export interface SupplierOffer {
  supplier_product_id: string;
  supplier_id: string;
  supplier_name: string;
  unit_price: string;
  minimum_order_quantity: string;
  pack_size: string;
  lead_time_days: number;
  availability_status: string;
  order_quantity: string;
  estimated_subtotal: string;
  is_preferred_supplier: boolean;
}

export interface SupplierSummary {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  is_active: boolean;
  offered_products_count: number;
  min_lead_time_days: number | null;
  avg_unit_price: string | null;
}

export interface RecommendedLine {
  product_id: string;
  sku: string;
  product_name: string;
  supplier_id: string;
  supplier_name: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  line_subtotal: string;
  line_tax: string;
  line_total: string;
  lead_time_days: number;
  is_out_of_stock: boolean;
  note: string | null;
}

export interface ProposedPurchaseOrder {
  supplier_id: string;
  supplier_name: string;
  currency_code: string;
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  max_lead_time_days: number;
  lines: RecommendedLine[];
}

export interface ExcludedRecommendation {
  product_id: string;
  sku: string;
  product_name: string;
  desired_quantity: string;
  reason: string;
}

export interface BudgetRecommendationPlan {
  currency_code: string;
  budget: string;
  total_allocated: string;
  remaining_budget: string;
  proposed_orders: ProposedPurchaseOrder[];
  excluded_items: ExcludedRecommendation[];
}

export interface PurchaseOrderDetail {
  id: string;
  po_number: string;
  supplier_id: string;
  supplier_name: string;
  status: string;
  version: number;
  currency_code: string;
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  notes: string | null;
  created_at: string;
}

export interface PendingApprovalItem {
  product_id: string;
  sku: string;
  product_name: string;
  quantity: string;
  unit_price: string;
  line_total: string;
}

export interface PendingApprovalDetail {
  id: string;
  purchase_order_id: string;
  purchase_order_version: number;
  content_hash: string;
  status: string;
  requested_at: string;
  po_number: string;
  supplier_name: string;
  currency_code: string;
  total_amount: string;
  items: PendingApprovalItem[];
}

export interface InvoiceSummary {
  invoice_id: string;
  invoice_number: string;
  customer_id: string;
  customer_name: string;
  invoice_date: string;
  due_date: string;
  currency_code: string;
  total_amount: string;
  paid_amount: string;
  outstanding_balance: string;
  status: string;
  is_overdue: boolean;
  days_overdue: number;
}

export interface WorkflowSummary {
  id: string;
  workflow_type: string;
  status: string;
  user_request: string;
  current_step: string | null;
  started_at: string;
  completed_at: string | null;
  events_count: number;
}

export interface AuditLogEntry {
  id: string;
  actor_type: string;
  action: string;
  entity_type: string;
  entity_id: string;
  new_state: Record<string, unknown> | null;
  created_at: string;
}

export interface AgentRunResponse {
  workflow_id: string;
  status: string;
  intent: string;
  budget_amount: string | null;
  currency_code: string;
  explanation: string;
  verification_notes: string[];
  recommendation_plan: BudgetRecommendationPlan | null;
  created_purchase_orders: Array<{
    id: string;
    po_number: string;
    status: string;
    total_amount: string;
  }>;
  approval_requests: Array<{
    id: string;
    purchase_order_id: string;
    status: string;
  }>;
  overdue_invoices_count: number;
}

const API_BASE = import.meta.env.VITE_API_BASE ?? '';

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Content-Type', 'application/json');
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  me: (token: string) => request<UserMe>('/api/v1/auth/me', {}, token),

  overview: (token: string, businessId: string) =>
    request<Overview>(`/api/v1/businesses/${businessId}/overview`, {}, token),

  inventoryProducts: (token: string, businessId: string) =>
    request<InventoryProduct[]>(
      `/api/v1/businesses/${businessId}/inventory/products`,
      {},
      token,
    ),

  recordStockMovement: (
    token: string,
    businessId: string,
    payload: {
      product_id: string;
      location_id: string;
      movement_type: string;
      quantity_change: string;
      notes?: string;
    },
  ) =>
    request(
      `/api/v1/businesses/${businessId}/inventory/movements`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  compareSuppliers: (
    token: string,
    businessId: string,
    productId: string,
    desiredQty: string,
  ) =>
    request<SupplierOffer[]>(
      `/api/v1/businesses/${businessId}/products/${productId}/suppliers?desired_quantity=${encodeURIComponent(desiredQty)}`,
      {},
      token,
    ),

  suppliers: (token: string, businessId: string) =>
    request<SupplierSummary[]>(`/api/v1/businesses/${businessId}/suppliers`, {}, token),

  purchaseOrders: (token: string, businessId: string) =>
    request<PurchaseOrderDetail[]>(
      `/api/v1/businesses/${businessId}/purchase-orders`,
      {},
      token,
    ),

  pendingApprovals: (token: string, businessId: string) =>
    request<PendingApprovalDetail[]>(
      `/api/v1/businesses/${businessId}/approvals/pending`,
      {},
      token,
    ),

  decideApproval: (
    token: string,
    businessId: string,
    approvalRequestId: string,
    decision: 'APPROVED' | 'REJECTED',
    comments?: string,
  ) =>
    request(
      `/api/v1/businesses/${businessId}/approvals/${approvalRequestId}/decide`,
      { method: 'POST', body: JSON.stringify({ decision, comments }) },
      token,
    ),

  executePurchaseOrder: (
    token: string,
    businessId: string,
    poId: string,
    locationId: string | null,
    receiveStock: boolean,
  ) =>
    request(
      `/api/v1/businesses/${businessId}/purchase-orders/${poId}/execute`,
      {
        method: 'POST',
        body: JSON.stringify({ location_id: locationId, receive_stock: receiveStock }),
      },
      token,
    ),

  overdueInvoices: (token: string, businessId: string) =>
    request<InvoiceSummary[]>(
      `/api/v1/businesses/${businessId}/invoices/overdue`,
      {},
      token,
    ),

  recordInvoicePayment: (
    token: string,
    businessId: string,
    invoiceId: string,
    payload: { amount: string; payment_date: string; reference?: string },
  ) =>
    request(
      `/api/v1/businesses/${businessId}/invoices/${invoiceId}/payments`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  workflows: (token: string, businessId: string) =>
    request<WorkflowSummary[]>(`/api/v1/businesses/${businessId}/workflows`, {}, token),

  auditLogs: (token: string, businessId: string) =>
    request<AuditLogEntry[]>(`/api/v1/businesses/${businessId}/audit-logs`, {}, token),

  runAgent: (
    token: string,
    businessId: string,
    payload: { message: string; create_draft_pos: boolean; use_llm: boolean },
  ) =>
    request<AgentRunResponse>(
      `/api/v1/businesses/${businessId}/agent/run`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),
};
