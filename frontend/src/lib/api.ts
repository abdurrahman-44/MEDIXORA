export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  request_id?: string;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    requestId?: string,
    details?: unknown
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || "/api/v1";

const ACCESS_TOKEN_KEY = "medixora_access_token";
const REFRESH_TOKEN_KEY = "medixora_refresh_token";

export const tokenStorage = {
  getAccessToken: () => sessionStorage.getItem(ACCESS_TOKEN_KEY),
  getRefreshToken: () => sessionStorage.getItem(REFRESH_TOKEN_KEY),
  setTokens: (accessToken: string, refreshToken: string) => {
    sessionStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
    sessionStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  },
  clear: () => {
    sessionStorage.removeItem(ACCESS_TOKEN_KEY);
    sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

let inflightRefresh: Promise<boolean> | null = null;

async function tryRefreshTokens(): Promise<boolean> {
  if (inflightRefresh) return inflightRefresh;
  const refreshToken = tokenStorage.getRefreshToken();
  if (!refreshToken) return false;

  inflightRefresh = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) {
        tokenStorage.clear();
        return false;
      }
      const data = (await res.json()) as TokenPairResponse;
      tokenStorage.setTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      inflightRefresh = null;
    }
  })();

  return inflightRefresh;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOnAuth = true
): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;
  const accessToken = tokenStorage.getAccessToken();

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (accessToken && !headers.Authorization) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(url, { ...options, headers });

  if (response.status === 401 && retryOnAuth && !normalizedPath.startsWith("/auth/")) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return apiRequest<T>(path, options, false);
    }
  }

  if (!response.ok) {
    let parsed: ApiErrorBody | null = null;
    try {
      parsed = (await response.json()) as ApiErrorBody;
    } catch {
      parsed = null;
    }
    throw new ApiClientError(
      parsed?.error?.message || `Request failed with status ${response.status}`,
      response.status,
      parsed?.error?.code || "HTTP_ERROR",
      parsed?.request_id,
      parsed?.error?.details
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function downloadAuthenticatedFile(
  path: string,
  fallbackFilename: string,
  retryOnAuth = true
): Promise<void> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE_URL}${normalizedPath}`;
  const accessToken = tokenStorage.getAccessToken();

  const headers: Record<string, string> = {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const response = await fetch(url, { headers });
  if (response.status === 401 && retryOnAuth) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return downloadAuthenticatedFile(path, fallbackFilename, false);
    }
  }
  if (!response.ok) {
    throw new ApiClientError(
      `Export failed with status ${response.status}`,
      response.status
    );
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = fallbackFilename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

// --- Pagination Envelope ---
export interface PaginatedResponse<T> {
  items: T[];
  meta: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
  };
}

// --- Phase 1: System ---
export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp_utc: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
  storage_backend: string;
  timestamp_utc: string;
}

export interface ModuleRolloutItem {
  code: string;
  name: string;
  phase: number;
  status: "active" | "planned" | string;
  api_prefix: string;
}

export interface SystemInfoResponse {
  service: string;
  full_name: string;
  version: string;
  environment: string;
  architecture: string;
  current_phase: number;
  total_phases: number;
  database_connected: boolean;
  system_settings_count: number | null;
  modules: ModuleRolloutItem[];
  timestamp_utc: string;
}

export const systemApi = {
  getHealth: () => apiRequest<HealthResponse>("/health", {}, false),
  getReadiness: () => apiRequest<ReadinessResponse>("/health/ready", {}, false),
  getSystemInfo: () => apiRequest<SystemInfoResponse>("/system/info", {}, false),
};

// --- Phase 2: Auth ---
export interface AuthenticatedUser {
  id: string;
  company_id: string;
  email: string;
  username: string;
  full_name: string;
  is_superuser: boolean;
  must_change_password: boolean;
  default_branch_id: string | null;
  default_warehouse_id: string | null;
  last_login_at: string | null;
  roles: string[];
  permissions: string[];
  has_company_scope: boolean;
  allowed_branch_ids: string[];
  allowed_warehouse_ids: string[];
}

export interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthenticatedUser;
}

export const authApi = {
  login: (identifier: string, password: string) =>
    apiRequest<TokenPairResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      },
      false
    ),
  me: () => apiRequest<AuthenticatedUser>("/auth/me"),
  logout: (refreshToken: string | null, allSessions = false) =>
    apiRequest<void>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({
        refresh_token: refreshToken,
        all_sessions: allSessions,
      }),
    }),
};

// --- Phase 2: Enterprise Administration ---
export interface Company {
  id: string;
  code: string;
  name: string;
  legal_name: string;
  registration_number: string | null;
  tax_id: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  currency_code: string;
  timezone: string;
  is_active: boolean;
}

export interface SystemSetting {
  id: string;
  setting_key: string;
  category: string;
  value_json: Record<string, unknown>;
  description: string | null;
  is_public: boolean;
  updated_at: string;
}

export interface Branch {
  id: string;
  code: string;
  name: string;
  branch_type: "HEAD_OFFICE" | "MANUFACTURING" | "PHARMACY" | string;
  license_number: string | null;
  email: string | null;
  city: string | null;
  country: string | null;
  is_active: boolean;
}

export interface Warehouse {
  id: string;
  code: string;
  name: string;
  branch_id: string | null;
  warehouse_type: string;
  temperature_controlled: boolean;
  min_temp_c: string | null;
  max_temp_c: string | null;
  is_active: boolean;
}

export interface Department {
  id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface Employee {
  id: string;
  employee_code: string;
  first_name: string;
  last_name: string;
  email: string;
  job_title: string;
  employment_status: string;
  branch_id: string | null;
  warehouse_id: string | null;
  department_id: string | null;
  hire_date: string | null;
}

export interface Role {
  id: string;
  code: string;
  name: string;
  description: string | null;
  scope_level: string;
  is_system_role: boolean;
  is_active: boolean;
  permission_codes: string[];
}

export interface UserAccount {
  id: string;
  email: string;
  username: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  last_login_at: string | null;
  role_assignments: {
    id: string;
    role_id: string;
    role_code: string;
    role_name: string;
    scope_level: string;
    branch_id: string | null;
    warehouse_id: string | null;
  }[];
}

export interface AuditLogItem {
  id: string;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}

export const enterpriseApi = {
  getCompany: () => apiRequest<Company>("/companies/current"),
  updateCompany: (payload: Partial<Company>) =>
    apiRequest<Company>("/companies/current", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listSettings: () => apiRequest<SystemSetting[]>("/companies/settings"),
  listBranches: () => apiRequest<Branch[]>("/branches"),
  createBranch: (payload: {
    code: string;
    name: string;
    branch_type: string;
    city?: string;
    license_number?: string;
  }) =>
    apiRequest<Branch>("/branches", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listWarehouses: () => apiRequest<Warehouse[]>("/warehouses"),
  createWarehouse: (payload: {
    code: string;
    name: string;
    warehouse_type: string;
    temperature_controlled: boolean;
    min_temp_c?: number | null;
    max_temp_c?: number | null;
  }) =>
    apiRequest<Warehouse>("/warehouses", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listDepartments: () => apiRequest<Department[]>("/departments"),
  listEmployees: (page = 1, pageSize = 20, search = "") => {
    const q = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (search.trim()) q.set("search", search.trim());
    return apiRequest<PaginatedResponse<Employee>>(`/employees?${q.toString()}`);
  },
  listRoles: () => apiRequest<Role[]>("/roles"),
  listUsers: (page = 1, pageSize = 20) =>
    apiRequest<PaginatedResponse<UserAccount>>(
      `/users?page=${page}&page_size=${pageSize}`
    ),
  listAuditLogs: (page = 1, pageSize = 25, action = "") => {
    const q = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (action.trim()) q.set("action", action.trim());
    return apiRequest<PaginatedResponse<AuditLogItem>>(`/audit?${q.toString()}`);
  },
};

// --- Phase 3: Products, Categories, UoM & Suppliers ---
export interface ProductCategory {
  id: string;
  code: string;
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface UnitOfMeasure {
  id: string;
  code: string;
  name: string;
  uom_type: string;
}

export interface ProductUnit {
  id: string;
  uom_id: string;
  uom_code: string;
  uom_name: string;
  conversion_factor: string;
  barcode: string | null;
}

export interface Product {
  id: string;
  category_id: string;
  category_name: string;
  base_uom_id: string;
  base_uom_code: string;
  product_type: string;
  product_code: string;
  sku: string;
  barcode: string | null;
  generic_name: string;
  brand_name: string;
  dosage_form: string | null;
  strength_label: string | null;
  storage_condition: string;
  min_storage_temp_c: string | null;
  max_storage_temp_c: string | null;
  requires_prescription: boolean;
  is_controlled_substance: boolean;
  reorder_level: string;
  standard_cost: string;
  unit_sell_price: string;
  status: string;
  units: ProductUnit[];
}

export interface SupplierVerification {
  id: string;
  verification_type: string;
  certificate_number: string | null;
  issuing_authority: string | null;
  outcome: string;
  verified_at: string;
  expires_at: string | null;
  findings: string | null;
}

export interface Supplier {
  id: string;
  code: string;
  name: string;
  legal_name: string;
  supplier_type: string;
  license_number: string | null;
  email: string | null;
  city: string | null;
  country: string | null;
  payment_terms_days: number;
  currency_code: string;
  verification_status: string;
  rating_score: string | null;
  is_active: boolean;
  verifications: SupplierVerification[];
}

export const productsApi = {
  listCategories: () => apiRequest<ProductCategory[]>("/products/categories"),
  createCategory: (payload: { code: string; name: string; description?: string }) =>
    apiRequest<ProductCategory>("/products/categories", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listUoms: () => apiRequest<UnitOfMeasure[]>("/products/uoms"),
  createUom: (payload: { code: string; name: string; uom_type: string }) =>
    apiRequest<UnitOfMeasure>("/products/uoms", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listProducts: (params: {
    page?: number;
    pageSize?: number;
    productType?: string;
    search?: string;
  }) => {
    const q = new URLSearchParams({
      page: String(params.page ?? 1),
      page_size: String(params.pageSize ?? 20),
    });
    if (params.productType) q.set("product_type", params.productType);
    if (params.search?.trim()) q.set("search", params.search.trim());
    return apiRequest<PaginatedResponse<Product>>(`/products?${q.toString()}`);
  },
  createProduct: (payload: {
    category_id: string;
    base_uom_id: string;
    product_type: string;
    product_code: string;
    sku: string;
    barcode?: string | null;
    generic_name: string;
    brand_name: string;
    dosage_form?: string;
    strength_label?: string;
    storage_condition: string;
    requires_prescription: boolean;
    reorder_level: number;
    standard_cost: number;
    unit_sell_price: number;
  }) =>
    apiRequest<Product>("/products", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  lookupBarcode: (barcode: string) =>
    apiRequest<{
      matched_barcode: string;
      matched_on: string;
      conversion_factor: string;
      unit_uom_code: string;
      product: Product;
    }>(`/products/barcode/${encodeURIComponent(barcode)}`),
};

export const suppliersApi = {
  listSuppliers: (params: {
    page?: number;
    pageSize?: number;
    verificationStatus?: string;
    search?: string;
  }) => {
    const q = new URLSearchParams({
      page: String(params.page ?? 1),
      page_size: String(params.pageSize ?? 20),
    });
    if (params.verificationStatus) q.set("verification_status", params.verificationStatus);
    if (params.search?.trim()) q.set("search", params.search.trim());
    return apiRequest<PaginatedResponse<Supplier>>(`/suppliers?${q.toString()}`);
  },
  createSupplier: (payload: {
    code: string;
    name: string;
    legal_name: string;
    supplier_type: string;
    license_number?: string;
    city?: string;
    country?: string;
    payment_terms_days: number;
  }) =>
    apiRequest<Supplier>("/suppliers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  recordVerification: (
    supplierId: string,
    payload: {
      verification_type: string;
      certificate_number?: string;
      issuing_authority?: string;
      outcome: string;
      findings?: string;
    }
  ) =>
    apiRequest<SupplierVerification>(`/suppliers/${supplierId}/verifications`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

// --- Phase 4-11: Full ERP Module Clients ---
export const erpApi = {
  // Inventory & Procurement
  listPurchaseOrders: () => apiRequest<Array<Record<string, unknown>>>("/procurement/purchase-orders"),
  createPurchaseOrder: (payload: {
    supplier_id: string;
    destination_warehouse_id: string;
    po_number: string;
    order_date: string;
    items: { product_id: string; quantity_ordered: number; unit_price: number }[];
  }) =>
    apiRequest<Record<string, unknown>>("/procurement/purchase-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listGoodsReceipts: () => apiRequest<Array<Record<string, unknown>>>("/procurement/goods-receipts"),
  approvePurchaseOrder: (poId: string) =>
    apiRequest<Record<string, unknown>>(`/procurement/purchase-orders/${poId}/approve`, { method: "POST" }),
  listBatches: () =>
    apiRequest<
      PaginatedResponse<{
        id: string;
        product_id: string;
        batch_number: string;
        expiry_date: string;
        status: string;
        initial_quantity: string;
      }>
    >("/inventory/batches?page=1&page_size=50"),
  listBalances: () =>
    apiRequest<
      Array<{
        id: string;
        product_id: string;
        product_sku: string;
        product_name: string;
        batch_id: string;
        batch_number: string;
        batch_status: string;
        expiry_date: string;
        location_type: string;
        location_id: string;
        quantity_on_hand: string;
        quantity_reserved: string;
        quantity_quarantined: string;
        quantity_recalled: string;
        stock_value: string;
      }>
    >("/inventory/balances"),
  getValuation: () =>
    apiRequest<{
      total_on_hand_value: string;
      total_quarantine_value: string;
      total_damaged_value: string;
      total_recalled_value: string;
      expiring_within_90_days_batches: number;
      below_reorder_products: number;
    }>("/inventory/valuation"),
  listLedger: () => apiRequest<PaginatedResponse<Record<string, unknown>>>("/inventory/ledger?page=1&page_size=25"),

  // Manufacturing & Quality
  listFormulations: () => apiRequest<Array<Record<string, unknown>>>("/manufacturing/formulations"),
  listProductionOrders: () => apiRequest<Array<Record<string, unknown>>>("/manufacturing/orders"),
  createProductionOrder: (payload: {
    branch_id: string;
    source_warehouse_id: string;
    target_warehouse_id: string;
    formulation_id: string;
    order_number: string;
    planned_quantity: number;
    planned_start_date: string;
  }) =>
    apiRequest<Record<string, unknown>>("/manufacturing/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reserveProductionMaterials: (orderId: string) =>
    apiRequest<Record<string, unknown>>(`/manufacturing/orders/${orderId}/reserve-materials`, { method: "POST" }),
  startProductionOrder: (orderId: string) =>
    apiRequest<Record<string, unknown>>(`/manufacturing/orders/${orderId}/start`, { method: "POST" }),
  completeProductionOrder: (
    orderId: string,
    payload: { batch_number: string; actual_quantity: number }
  ) =>
    apiRequest<Record<string, unknown>>(`/manufacturing/orders/${orderId}/complete`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listInspections: () => apiRequest<Array<Record<string, unknown>>>("/quality/inspections"),
  createInspection: (payload: {
    batch_id: string;
    inspection_number: string;
    inspection_type: string;
  }) =>
    apiRequest<Record<string, unknown>>("/quality/inspections", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  addLabTestResult: (
    inspectionId: string,
    payload: { test_name: string; observed_value: string; unit?: string; passed: boolean }
  ) =>
    apiRequest<Record<string, unknown>>(`/quality/inspections/${inspectionId}/tests`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  decideBatchRelease: (
    inspectionId: string,
    payload: { decision: "RELEASED" | "REJECTED" | "QUARANTINE_EXTENDED"; rationale: string }
  ) =>
    apiRequest<Record<string, unknown>>(`/quality/inspections/${inspectionId}/decide`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listNcrs: () => apiRequest<Array<Record<string, unknown>>>("/quality/non-conformances"),
  listRecalls: () => apiRequest<Array<Record<string, unknown>>>("/quality/recalls"),
  initiateRecall: (payload: {
    product_id: string;
    recall_number: string;
    severity_class: string;
    reason: string;
    batch_ids: string[];
  }) =>
    apiRequest<Record<string, unknown>>("/quality/recalls", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Logistics & Pharmacy POS / Rx
  listTransfers: () => apiRequest<Array<Record<string, unknown>>>("/transfers"),
  createTransfer: (payload: {
    source_warehouse_id: string;
    destination_warehouse_id: string;
    transfer_number: string;
    items: { product_id: string; quantity_requested: number }[];
  }) =>
    apiRequest<Record<string, unknown>>("/transfers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  approveTransfer: (id: string) => apiRequest<Record<string, unknown>>(`/transfers/${id}/approve`, { method: "POST" }),
  dispatchTransfer: (id: string) => apiRequest<Record<string, unknown>>(`/transfers/${id}/dispatch`, { method: "POST" }),
  receiveTransfer: (id: string) => apiRequest<Record<string, unknown>>(`/transfers/${id}/receive`, { method: "POST" }),
  listDistributionOrders: () => apiRequest<Array<Record<string, unknown>>>("/distribution/orders"),
  listSales: () => apiRequest<Array<Record<string, unknown>>>("/pos/sales"),
  checkoutPosSale: (payload: {
    branch_id: string;
    invoice_number: string;
    prescription_id?: string | null;
    payment_method: string;
    items: { product_id: string; quantity: number }[];
  }) =>
    apiRequest<Record<string, unknown>>("/pos/sales", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  refundPosSale: (saleId: string, payload: { return_number: string; reason: string }) =>
    apiRequest<Record<string, unknown>>(`/pos/sales/${saleId}/return`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPrescriptions: () => apiRequest<Array<Record<string, unknown>>>("/prescriptions"),
  registerPrescription: (payload: {
    branch_id: string;
    prescription_number: string;
    patient_reference_code: string;
    prescriber_name: string;
    prescriber_license: string;
    items: { product_id: string; quantity_prescribed: number }[];
  }) =>
    apiRequest<Record<string, unknown>>("/prescriptions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reviewPrescription: (id: string, payload: { approved: boolean; review_notes: string }) =>
    apiRequest<Record<string, unknown>>(`/prescriptions/${id}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Finance & HR
  listAccounts: () => apiRequest<Array<{ id: string; account_code: string; name: string; account_type: string }>>("/finance/accounts"),
  listJournalEntries: () => apiRequest<Array<Record<string, unknown>>>("/finance/journal-entries"),
  postJournalEntry: (payload: {
    entry_number: string;
    entry_date: string;
    description: string;
    lines: { account_id: string; debit_amount: number; credit_amount: number; memo?: string }[];
  }) =>
    apiRequest<Record<string, unknown>>("/finance/journal-entries", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reverseJournalEntry: (entryId: string) =>
    apiRequest<Record<string, unknown>>(`/finance/journal-entries/${entryId}/reverse`, { method: "POST" }),
  getProfitAndLoss: () =>
    apiRequest<{
      total_revenue: string;
      total_expenses: string;
      net_profit: string;
      total_assets_debit_net: string;
      total_liabilities_credit_net: string;
      journal_entries_count: number;
    }>("/finance/profit-and-loss"),
  getHrSummary: () =>
    apiRequest<{
      total_employees: number;
      pending_leave_requests: number;
      total_payroll_disbursed: string;
    }>("/hr/summary"),

  // AI Intelligence
  runAiAnalytics: () =>
    apiRequest<{ predictions_generated: number; summary: string; advisory_only: boolean }>(
      "/ai/run-analytics",
      { method: "POST" }
    ),
  listAiPredictions: () =>
    apiRequest<
      Array<{
        id: string;
        prediction_type: string;
        entity_type: string;
        risk_level: string;
        confidence_score: string;
        output: Record<string, unknown>;
        predicted_at: string;
      }>
    >("/ai/predictions"),

  // Notifications & Reports
  listNotifications: () =>
    apiRequest<
      Array<{
        id: string;
        category: string;
        severity: string;
        title: string;
        message: string;
        is_read: boolean;
      }>
    >("/notifications"),
  generateAlerts: () => apiRequest<{ alerts_created: number }>("/notifications/generate-alerts", { method: "POST" }),
  markNotificationRead: (id: string) =>
    apiRequest<Record<string, unknown>>(`/notifications/${id}/read`, { method: "PATCH" }),
  getExecutiveSummary: () =>
    apiRequest<{
      organization: { branches: number; warehouses: number; employees: number };
      catalog_and_supply: { products: number; verified_suppliers: number; purchase_orders: number };
      manufacturing_and_quality: {
        production_orders: number;
        qc_inspections: number;
        batches_pending_qc: number;
        batches_released: number;
        active_recalls: number;
      };
      inventory_and_sales: {
        total_on_hand_units: string;
        pos_sales_count: number;
        pos_revenue_total: string;
      };
    }>("/reports/executive-summary"),
  downloadExecutivePdf: () =>
    downloadAuthenticatedFile("/reports/export/executive-report.pdf", "medixora-executive-report.pdf"),
  downloadInventoryCsv: () =>
    downloadAuthenticatedFile("/reports/export/inventory.csv", "medixora-inventory-report.csv"),
};
