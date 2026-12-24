export interface BusinessSummary {
  id: string;
  name: string;
  industry: string | null;
  currency_code: string;
  timezone: string;
  purchasing_budget: string | null;
  role: string;
}

export interface UserMe {
  id: string;
  email: string;
  full_name: string;
  businesses: BusinessSummary[];
}

export interface BusinessMember {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

export interface Overview {
  business_id: string;
  business_name: string;
  currency_code: string;
  purchasing_budget: string | null;
  total_products: number;
  low_stock_count: number;
  out_of_stock_count: number;
  active_suppliers_count: number;
  pending_approvals_count: number;
  overdue_invoices_count: number;
  overdue_balance_total: string;
  default_location_id: string | null;
}

export interface ProductCategory {
  id: string;
  name: string;
  description: string | null;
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
  avg_daily_sales: string;
  days_of_stock_left: string | null;
  min_lead_time_days: number | null;
  demand_risk: string;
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

export interface PendingApprovalItem {
  product_id: string;
  sku: string;
  product_name: string;
  quantity: string;
  unit_price: string;
  line_total: string;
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
  items: PendingApprovalItem[];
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

export interface Customer {
  id: string;
  customer_code: string;
  name: string;
  email: string | null;
  phone: string | null;
  billing_address: string | null;
  is_active: boolean;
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
  thread_id: string | null;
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
  thread_id: string;
  status: string;
  intent: string;
  model_used: string;
  budget_amount: string | null;
  currency_code: string;
  explanation: string;
  verification_notes: string[];
  demand_warnings: string[];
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

  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    business_name: string;
    industry?: string;
    currency_code?: string;
    purchasing_budget?: string | null;
  }) =>
    request<{ access_token: string; token_type: string }>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: (token: string) => request<UserMe>('/api/v1/auth/me', {}, token),

  createBusiness: (
    token: string,
    payload: {
      name: string;
      industry?: string;
      currency_code: string;
      purchasing_budget?: string | null;
    },
  ) =>
    request<BusinessSummary>(
      '/api/v1/businesses',
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  updateBusinessBudget: (
    token: string,
    businessId: string,
    purchasingBudget: string | null,
  ) =>
    request<BusinessSummary>(
      `/api/v1/businesses/${businessId}/budget`,
      {
        method: 'PATCH',
        body: JSON.stringify({ purchasing_budget: purchasingBudget }),
      },
      token,
    ),

  listMembers: (token: string, businessId: string) =>
    request<BusinessMember[]>(`/api/v1/businesses/${businessId}/members`, {}, token),

  inviteMember: (
    token: string,
    businessId: string,
    payload: { email: string; full_name: string; role: string; password?: string },
  ) =>
    request<BusinessMember>(
      `/api/v1/businesses/${businessId}/members`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  overview: (token: string, businessId: string) =>
    request<Overview>(`/api/v1/businesses/${businessId}/overview`, {}, token),

  categories: (token: string, businessId: string) =>
    request<ProductCategory[]>(`/api/v1/businesses/${businessId}/categories`, {}, token),

  createCategory: (
    token: string,
    businessId: string,
    payload: { name: string; description?: string },
  ) =>
    request<ProductCategory>(
      `/api/v1/businesses/${businessId}/categories`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  inventoryProducts: (token: string, businessId: string) =>
    request<InventoryProduct[]>(
      `/api/v1/businesses/${businessId}/inventory/products`,
      {},
      token,
    ),

  createProduct: (
    token: string,
    businessId: string,
    payload: {
      sku: string;
      name: string;
      category_id?: string | null;
      unit_cost?: string;
      selling_price?: string;
      reorder_point: string;
      target_stock_quantity: string;
      initial_stock: string;
    },
  ) =>
    request<InventoryProduct>(
      `/api/v1/businesses/${businessId}/products`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  updateProduct: (
    token: string,
    businessId: string,
    productId: string,
    payload: {
      name?: string;
      category_id?: string | null;
      unit_cost?: string;
      selling_price?: string;
      reorder_point?: string;
      target_stock_quantity?: string;
    },
  ) =>
    request<InventoryProduct>(
      `/api/v1/businesses/${businessId}/products/${productId}`,
      { method: 'PATCH', body: JSON.stringify(payload) },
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

  createSupplier: (
    token: string,
    businessId: string,
    payload: { name: string; email?: string; phone?: string },
  ) =>
    request<SupplierSummary>(
      `/api/v1/businesses/${businessId}/suppliers`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  upsertSupplierOffer: (
    token: string,
    businessId: string,
    payload: {
      supplier_id: string;
      product_id: string;
      unit_price: string;
      minimum_order_quantity: string;
      pack_size: string;
      lead_time_days: number;
      availability_status: string;
    },
  ) =>
    request(
      `/api/v1/businesses/${businessId}/supplier-products`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  quickDraftPo: (
    token: string,
    businessId: string,
    productId: string,
    supplierId: string,
  ) =>
    request<{
      purchase_order: { id: string; po_number: string; total_amount: string; currency_code: string };
      approval_request: { id: string; status: string };
      message: string;
    }>(
      `/api/v1/businesses/${businessId}/products/${productId}/quick-po`,
      { method: 'POST', body: JSON.stringify({ supplier_id: supplierId }) },
      token,
    ),

  purchaseOrders: (token: string, businessId: string) =>
    request<PurchaseOrderDetail[]>(
      `/api/v1/businesses/${businessId}/purchase-orders`,
      {},
      token,
    ),

  updatePurchaseOrder: (
    token: string,
    businessId: string,
    poId: string,
    payload: {
      items: Array<{
        product_id: string;
        quantity: string;
        unit_price: string;
        tax_rate: string;
      }>;
      notes?: string;
    },
  ) =>
    request(
      `/api/v1/businesses/${businessId}/purchase-orders/${poId}`,
      { method: 'PATCH', body: JSON.stringify(payload) },
      token,
    ),

  submitPurchaseOrder: (token: string, businessId: string, poId: string) =>
    request(
      `/api/v1/businesses/${businessId}/purchase-orders/${poId}/submit`,
      { method: 'POST' },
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

  customers: (token: string, businessId: string) =>
    request<Customer[]>(`/api/v1/businesses/${businessId}/customers`, {}, token),

  createCustomer: (
    token: string,
    businessId: string,
    payload: { customer_code: string; name: string; email?: string; phone?: string },
  ) =>
    request<Customer>(
      `/api/v1/businesses/${businessId}/customers`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    ),

  allInvoices: (token: string, businessId: string) =>
    request<InvoiceSummary[]>(`/api/v1/businesses/${businessId}/invoices`, {}, token),

  createInvoice: (
    token: string,
    businessId: string,
    payload: {
      customer_id: string;
      invoice_number: string;
      invoice_date: string;
      due_date: string;
      total_amount: string;
    },
  ) =>
    request<InvoiceSummary>(
      `/api/v1/businesses/${businessId}/invoices`,
      { method: 'POST', body: JSON.stringify(payload) },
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

  agentModels: (token: string, businessId: string) =>
    request<{ default_model: string; models: string[] }>(
      `/api/v1/businesses/${businessId}/agent/models`,
      {},
      token,
    ),

  streamAgent: async (
    token: string,
    businessId: string,
    payload: {
      message: string;
      create_draft_pos: boolean;
      use_llm: boolean;
      thread_id?: string | null;
      model_name?: string | null;
    },
    handlers: {
      onStatus: (step: string, label: string) => void;
      onToken: (tokenChunk: string) => void;
      onResult?: (res: AgentRunResponse) => void;
    },
  ): Promise<AgentRunResponse> => {
    const res = await fetch(`${API_BASE}/api/v1/businesses/${businessId}/agent/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(payload),
    });

    if (!res.ok || !res.body) {
      throw new Error(`Agent stream failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finalResult: AgentRunResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line.startsWith('data: ')) continue;
        const evt = JSON.parse(line.slice(6)) as {
          type: string;
          step?: string;
          label?: string;
          token?: string;
          data?: AgentRunResponse;
          detail?: string;
        };
        if (evt.type === 'status' && evt.step && evt.label) {
          handlers.onStatus(evt.step, evt.label);
        } else if (evt.type === 'token' && evt.token) {
          handlers.onToken(evt.token);
        } else if (evt.type === 'result' && evt.data) {
          finalResult = evt.data;
          handlers.onResult?.(finalResult);
        } else if (evt.type === 'error') {
          throw new Error(evt.detail ?? 'Agent execution error');
        }
      }
    }

    if (!finalResult) {
      throw new Error('Agent stream ended without a final result.');
    }
    return finalResult;
  },
};
