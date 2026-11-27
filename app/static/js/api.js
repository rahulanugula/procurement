// Centralized API Client for School Procurement Management Platform
const API = {
  baseUrl: window.location.origin,

  getToken() {
    return localStorage.getItem('procure_token') || '';
  },

  setToken(token) {
    if (token) {
      localStorage.setItem('procure_token', token);
    } else {
      localStorage.removeItem('procure_token');
    }
  },

  getUser() {
    const u = localStorage.getItem('procure_user');
    return u ? JSON.parse(u) : null;
  },

  setUser(user) {
    if (user) {
      localStorage.setItem('procure_user', JSON.stringify(user));
    } else {
      localStorage.removeItem('procure_user');
    }
  },

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const headers = {
      'Content-Type': 'application/json',
      ...options.headers,
    };

    const token = this.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const config = {
      ...options,
      headers,
    };

    try {
      const response = await fetch(url, config);
      if (response.status === 401) {
        this.setToken(null);
        this.setUser(null);
        window.dispatchEvent(new CustomEvent('auth:expired'));
        throw new Error('Authentication expired. Please log in again.');
      }

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || data.message || 'Request failed');
      }
      return data;
    } catch (err) {
      console.error(`API Error on [${options.method || 'GET'} ${endpoint}]:`, err);
      throw err;
    }
  },

  // Auth
  async login(username, password) {
    const res = await this.request('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    this.setToken(res.access_token);
    this.setUser(res.user);
    return res;
  },

  async getProfile() {
    return this.request('/api/auth/me');
  },

  async getDemoUsers() {
    return this.request('/api/auth/demo-users');
  },

  logout() {
    this.setToken(null);
    this.setUser(null);
    window.location.reload();
  },

  // AI Intelligence
  async analyzeAIRequest(text, department_id = null) {
    return this.request('/api/ai/analyze-request', {
      method: 'POST',
      body: JSON.stringify({ text, department_id }),
    });
  },

  // Departments
  async getDepartments() {
    return this.request('/api/departments');
  },

  async getDepartment(id) {
    return this.request(`/api/departments/${id}`);
  },

  // Inventory & Store
  async getInventory(category = '', lowStockOnly = false) {
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (lowStockOnly) params.append('low_stock_only', 'true');
    return this.request(`/api/inventory?${params.toString()}`);
  },

  async getLowStockAlerts() {
    return this.request('/api/inventory/low-stock-alerts');
  },

  async updateStock(id, data) {
    return this.request(`/api/inventory/${id}/stock`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  // Vendors
  async getVendors(category = '', status = '') {
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (status) params.append('status', status);
    return this.request(`/api/vendors?${params.toString()}`);
  },

  // -------------------------------------------------------------
  // 1. REQUIREMENTS & STORE ISSUE (Point 1, 2, 3, 4, 16)
  // -------------------------------------------------------------
  async getRequirements(status = '', departmentId = null) {
    const params = new URLSearchParams();
    if (status) params.append('status_filter', status);
    if (departmentId) params.append('department_id', departmentId);
    return this.request(`/api/requirements?${params.toString()}`);
  },

  async getRequirement(id) {
    return this.request(`/api/requirements/${id}`);
  },

  async createRequirement(data) {
    return this.request('/api/requirements', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async deptApproveRequirement(id, data) {
    return this.request(`/api/requirements/${id}/dept-approval`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async performStockCheck(id, notes = '') {
    const params = new URLSearchParams();
    if (notes) params.append('notes', notes);
    return this.request(`/api/requirements/${id}/stock-check?${params.toString()}`, {
      method: 'POST',
    });
  },

  async executeStoreIssue(id, data) {
    return this.request(`/api/requirements/${id}/execute-store-issue`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async createPRForShortage(id, procurement_route = 'Standard RFQ', justification = '') {
    const params = new URLSearchParams();
    params.append('procurement_route', procurement_route);
    if (justification) params.append('justification', justification);
    return this.request(`/api/requirements/${id}/create-pr-for-shortage?${params.toString()}`, {
      method: 'POST',
    });
  },

  // -------------------------------------------------------------
  // 2. PURCHASE REQUISITIONS & VENDOR SELECTION (Point 5, 6, 7, 8, 9, 10)
  // -------------------------------------------------------------
  async getPRs(status = '', departmentId = null) {
    const params = new URLSearchParams();
    if (status) params.append('status_filter', status);
    if (departmentId) params.append('department_id', departmentId);
    return this.request(`/api/purchase-requisitions?${params.toString()}`);
  },

  async getPR(id) {
    return this.request(`/api/purchase-requisitions/${id}`);
  },

  async performBudgetCheck(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/budget-check`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async selectProcurementRoute(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/select-route`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async submitPRQuotation(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/quotations`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async reviewQuotationCommercial(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/commercial-evaluation`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async selectVendor(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/select-vendor`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async approvePurchase(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/purchase-approval`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async issuePOFromPR(id, data) {
    return this.request(`/api/purchase-requisitions/${id}/issue-po`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  // -------------------------------------------------------------
  // 3. PURCHASE ORDERS & TRACKING (Point 10 & 11)
  // -------------------------------------------------------------
  async getPurchaseOrders(status = '') {
    const params = new URLSearchParams();
    if (status) params.append('status_filter', status);
    return this.request(`/api/purchase-orders?${params.toString()}`);
  },

  async getPurchaseOrder(id) {
    return this.request(`/api/purchase-orders/${id}`);
  },

  async updatePOStatus(id, data) {
    return this.request(`/api/purchase-orders/${id}/status`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  // -------------------------------------------------------------
  // 4. GOODS RECEIPT, INSPECTION & DESTINATION ROUTING (Point 12, 13, 14)
  // -------------------------------------------------------------
  async getReceipts(poId = null) {
    const params = new URLSearchParams();
    if (poId) params.append('po_id', poId);
    return this.request(`/api/receipts-and-invoices/receipts?${params.toString()}`);
  },

  async createGoodsReceipt(data) {
    return this.request('/api/receipts-and-invoices/receipts', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async inspectGoods(receiptId, data) {
    return this.request(`/api/receipts-and-invoices/receipts/${receiptId}/inspect`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  // -------------------------------------------------------------
  // 5. INVOICING & PAYMENT (Point 15)
  // -------------------------------------------------------------
  async getInvoices(poId = null) {
    const params = new URLSearchParams();
    if (poId) params.append('po_id', poId);
    return this.request(`/api/receipts-and-invoices/invoices?${params.toString()}`);
  },

  async submitVendorInvoice(data) {
    return this.request('/api/receipts-and-invoices/invoices', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async approveInvoicePayment(invoiceId, data) {
    return this.request(`/api/receipts-and-invoices/invoices/${invoiceId}/approve`, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async processPayment(data) {
    return this.request('/api/receipts-and-invoices/payments', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  // Comments & Notifications & Analytics
  async getComments(requestId) {
    return this.request(`/api/comments/request/${requestId}`);
  },

  async addComment(data) {
    return this.request('/api/comments', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  async getNotifications() {
    return this.request('/api/notifications');
  },

  async markNotificationRead(id) {
    return this.request(`/api/notifications/${id}/read`, { method: 'POST' });
  },

  async markAllNotificationsRead() {
    return this.request('/api/notifications/mark-all-read', { method: 'POST' });
  },

  async getAnalyticsSummary() {
    return this.request('/api/analytics/summary');
  },

  async getAuditLogs() {
    return this.request('/api/audit-logs');
  }
};
