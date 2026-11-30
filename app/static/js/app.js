// Main UI Controller for EduProcure AI Platform - Revised Flow
const App = {
  currentTab: 'requirements',
  currentUser: null,
  charts: {},
  _reauthenticating: false,
  demoPasswords: {
    'admin': 'admin123',
    'it.head': 'head123',
    'it.teacher': 'teacher123',
    'store.manager': 'store123',
    'finance.officer': 'finance123',
    'tech.inspector': 'inspect123',
    'vendor.g': 'vendor123',
    'vendor.a': 'vendor123',
    'vendor.i': 'vendor123'
  },

  async ensureValidSession() {
    if (this._reauthenticating) return false;
    this._reauthenticating = true;
    const cachedUser = API.getUser();
    try {
      if (cachedUser && API.getToken()) {
        try {
          const freshUser = await API.getProfile();
          this.currentUser = freshUser;
          API.setUser(freshUser);
          return true;
        } catch (err) {
          console.warn('Cached session expired or invalid, re-authenticating...', err);
        }
      }

      const targetUser = (cachedUser && this.demoPasswords[cachedUser.username])
        ? cachedUser.username
        : 'admin';
      const loginRes = await API.login(targetUser, this.demoPasswords[targetUser]);
      this.currentUser = loginRes.user;
      return true;
    } catch (e) {
      console.error('Default login error:', e);
      return false;
    } finally {
      this._reauthenticating = false;
    }
  },

  async init() {
    window.addEventListener('auth:expired', async () => {
      if (this._reauthenticating) return;
      const ok = await this.ensureValidSession();
      if (ok) {
        this.updateUserUI();
        this.renderSidebar();
        this.navigate(this.currentTab || this.getDefaultTabForRole());
      }
    });

    await this.ensureValidSession();

    this.updateUserUI();
    this.renderSidebar();
    this.checkLowStock();
    this.loadNotifications();
    this.navigate(this.getDefaultTabForRole());

    setInterval(() => this.loadNotifications(), 15000);
  },

  getDefaultTabForRole() {
    const role = this.currentUser ? this.currentUser.role : 'Admin';
    if (role === 'Vendor') return 'vendor-portal';
    if (role === 'Store Manager') return 'store-workbench';
    if (role === 'Finance Officer') return 'finance-queue';
    if (role === 'Technical Inspector') return 'inspection-queue';
    return 'dashboard';
  },

  async quickLogin(username) {
    try {
      this.showToast(`Switching role to ${username}...`, 'info');
      const res = await API.login(username, this.demoPasswords[username] || 'admin123');
      this.currentUser = res.user;
      this.updateUserUI();
      this.renderSidebar();
      this.checkLowStock();
      this.loadNotifications();
      this.navigate(this.getDefaultTabForRole());
      this.showToast(`Active as: ${this.currentUser.full_name} (${this.currentUser.role})`, 'success');
    } catch (err) {
      this.showToast(`Login failed: ${err.message}`, 'danger');
    }
  },

  updateUserUI() {
    if (!this.currentUser) return;
    const initials = this.currentUser.full_name.split(' ').map(n => n[0]).join('').substring(0, 2);
    document.getElementById('user-avatar').textContent = initials;
    document.getElementById('user-name').textContent = this.currentUser.full_name;
    document.getElementById('user-role').textContent = this.currentUser.role;

    const affil = this.currentUser.department_name
      ? `• ${this.currentUser.department_name}`
      : (this.currentUser.vendor_name ? `• ${this.currentUser.vendor_name}` : '• Central Operations');

    document.getElementById('user-affiliation').textContent = affil;

    // Update demo-btn highlighting in both desktop role bar and mobile sidebar role switcher
    document.querySelectorAll('.demo-btn').forEach(btn => {
      if (btn.dataset.role === this.currentUser.username) {
        btn.classList.add('bg-blue-600', 'text-white', 'shadow-sm');
        btn.classList.remove('text-slate-300');
      } else {
        btn.classList.remove('bg-blue-600', 'text-white', 'shadow-sm');
        btn.classList.add('text-slate-300');
      }
    });
  },

  renderSidebar() {
    const nav = document.getElementById('sidebar-nav');
    nav.innerHTML = '';
    const role = this.currentUser ? this.currentUser.role : 'Admin';

    let links = [];

    if (role === 'Vendor') {
      links = [
        { id: 'vendor-portal', label: 'Vendor Dashboard', icon: 'store' },
        { id: 'purchase-requisitions', label: 'Open RFQs / Requisitions', icon: 'file-text' },
        { id: 'purchase-orders', label: 'Purchase Orders', icon: 'truck' },
        { id: 'invoices', label: 'My Invoices', icon: 'receipt' },
      ];
    } else if (role === 'Store Manager') {
      links = [
        { id: 'store-workbench', label: 'Store & Stock Checks', icon: 'clipboard-check' },
        { id: 'inventory', label: 'Warehouse Stock', icon: 'boxes' },
        { id: 'store-issues', label: 'Store Issue Vouchers', icon: 'arrow-up-right' },
        { id: 'goods-receipts', label: 'Goods Receipts (GRN)', icon: 'package-check' },
      ];
    } else if (role === 'Finance Officer') {
      links = [
        { id: 'finance-queue', label: 'PR Budget Validation', icon: 'wallet' },
        { id: 'invoices', label: 'Invoices & 3-Way Match', icon: 'receipt' },
        { id: 'departments', label: 'Department Budgets', icon: 'building-2' },
      ];
    } else if (role === 'Technical Inspector') {
      links = [
        { id: 'inspection-queue', label: 'Inspection & Acceptance', icon: 'check-square' },
        { id: 'goods-receipts', label: 'Received Consignments', icon: 'package-check' },
      ];
    } else if (role === 'Department Staff' || role === 'Department Head') {
      links = [
        { id: 'dashboard', label: 'Department Overview', icon: 'layout-dashboard' },
        { id: 'ai-assistant', label: 'Raise Requirement (AI)', icon: 'sparkles' },
        { id: 'requirements', label: 'Department Requirements', icon: 'file-text' },
        { id: 'purchase-orders', label: 'Orders & Deliveries', icon: 'package' },
      ];
    } else {
      // Admin / Chief Operations - Full System View
      links = [
        { id: 'dashboard', label: 'Executive Overview', icon: 'layout-dashboard' },
        { id: 'requirements', label: '1. Requirements & Issues', icon: 'file-text' },
        { id: 'purchase-requisitions', label: '2. Purchase Requisitions (PR)', icon: 'layers' },
        { id: 'purchase-orders', label: '3. Purchase Orders (PO)', icon: 'shopping-cart' },
        { id: 'goods-receipts', label: '4. Goods Receipt & Inspection', icon: 'package-check' },
        { id: 'invoices', label: '5. Invoicing & 3-Way Match', icon: 'receipt' },
        { id: 'inventory', label: 'Warehouse Inventory', icon: 'boxes' },
        { id: 'departments', label: 'Department Budgets', icon: 'building-2' },
        { id: 'vendors', label: 'Vendor Directory', icon: 'users' },
        { id: 'ai-assistant', label: 'AI Request Intelligence', icon: 'sparkles' },
        { id: 'audit-logs', label: 'Security & Audit Trail', icon: 'history' },
      ];
    }

    links.forEach(l => {
      const btn = document.createElement('button');
      btn.onclick = () => this.navigate(l.id);
      btn.className = `w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition ${
        this.currentTab === l.id ? 'bg-blue-600 text-white shadow-md shadow-blue-500/20' : 'text-slate-400 hover:text-white hover:bg-slate-800'
      }`;
      btn.innerHTML = `
        <div class="flex items-center gap-3">
          <i data-lucide="${l.icon}" class="w-4 h-4"></i>
          <span>${l.label}</span>
        </div>
      `;
      nav.appendChild(btn);
    });

    lucide.createIcons();
  },

  // Mobile sidebar toggle
  toggleMobileSidebar() {
    const sidebar = document.getElementById('app-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    if (!sidebar || !backdrop) return;
    const isOpen = !sidebar.classList.contains('-translate-x-full');
    if (isOpen) {
      sidebar.classList.add('-translate-x-full');
      backdrop.classList.add('hidden');
      document.body.classList.remove('overflow-hidden');
    } else {
      sidebar.classList.remove('-translate-x-full');
      backdrop.classList.remove('hidden');
      document.body.classList.add('overflow-hidden');
    }
  },

  closeMobileSidebar() {
    const sidebar = document.getElementById('app-sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    if (!sidebar || !backdrop) return;
    sidebar.classList.add('-translate-x-full');
    backdrop.classList.add('hidden');
    document.body.classList.remove('overflow-hidden');
  },

  async navigate(tab, params = {}) {
    this.currentTab = tab;
    this.closeMobileSidebar();
    this.renderSidebar();
    const container = document.getElementById('main-content');
    container.innerHTML = `
      <div class="flex items-center justify-center p-12">
        <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
      </div>
    `;

    try {
      if (tab === 'dashboard' || tab === 'vendor-portal') {
        await this.renderDashboard(container);
      } else if (tab === 'ai-assistant') {
        await this.renderAIAssistant(container);
      } else if (tab === 'requirements') {
        await this.renderRequirements(container, params);
      } else if (tab === 'store-workbench' || tab === 'store-issues') {
        await this.renderStoreWorkbench(container);
      } else if (tab === 'purchase-requisitions' || tab === 'finance-queue') {
        await this.renderPurchaseRequisitions(container, params);
      } else if (tab === 'purchase-orders') {
        await this.renderPurchaseOrders(container, params);
      } else if (tab === 'goods-receipts' || tab === 'inspection-queue') {
        await this.renderGoodsReceipts(container, params);
      } else if (tab === 'invoices') {
        await this.renderInvoices(container, params);
      } else if (tab === 'inventory') {
        await this.renderInventory(container, params);
      } else if (tab === 'departments') {
        await this.renderDepartments(container);
      } else if (tab === 'vendors') {
        await this.renderVendors(container);
      } else if (tab === 'audit-logs') {
        await this.renderAuditLogs(container);
      }
      lucide.createIcons();
    } catch (err) {
      container.innerHTML = `
        <div class="bg-red-50 border border-red-200 text-red-700 p-6 rounded-2xl">
          <h3 class="font-bold text-lg mb-1">Failed to load view</h3>
          <p class="text-sm">${err.message}</p>
          <button onclick="App.navigate('${tab}')" class="mt-4 px-4 py-2 bg-red-600 text-white rounded-lg text-sm font-medium">Retry</button>
        </div>
      `;
    }
  },

  // ------------------------------------------------------------------------
  // DASHBOARD VIEW WITH REVISED 18-POINT BUSINESS PRINCIPLE BANNER
  // ------------------------------------------------------------------------
  async renderDashboard(container) {
    const summary = await API.getAnalyticsSummary();
    const reqs = await API.getRequirements();
    const prs = await API.getPRs();
    const pos = await API.getPurchaseOrders();

    container.innerHTML = `
      <div class="space-y-6">
        <!-- Revised 18-Point Principle Banner -->
        <div class="bg-gradient-to-r from-blue-900 via-indigo-900 to-slate-900 text-white p-6 rounded-3xl shadow-xl relative overflow-hidden">
          <div class="relative z-10 max-w-4xl space-y-2">
            <div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-blue-500/20 text-blue-300 text-xs font-semibold border border-blue-400/30">
              <i data-lucide="shield-check" class="w-3.5 h-3.5"></i> Requirement-First Procurement Architecture — Phase 1
            </div>
            <h2 class="text-2xl font-bold tracking-tight">A Requirement is NOT automatically a Purchase</h2>
            <p class="text-xs text-slate-300 leading-relaxed max-w-3xl">
              The system determines fulfillment method <em>after</em> checking availability.
              Stock is deducted only via a Store Issue transaction — never on approval.
              A PR is raised only for shortages or services. PO is issued only after
              vendor selection and formal purchase approval. Receipt and acceptance are separate events.
              All purchased goods are routed to Stock, Dept, Asset, or User — services have no stock movement.
            </p>
          </div>

          <!-- Full Revised Flow Stepper — 16 Steps -->
          <div class="mt-5 pt-4 border-t border-slate-700/60 overflow-x-auto pb-1">
            <div class="flex items-stretch gap-0 text-[10px] font-mono min-w-max">

              <!-- Step 1 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-blue-700/60 border border-blue-400/50 text-blue-200 rounded-l-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-blue-300 mb-0.5">1 · Requester</div>
                  Requirement Raised<br><span class="text-[9px] opacity-70">Goods or Service</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 2 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-slate-700/60 border border-slate-500/40 text-slate-300 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-slate-400 mb-0.5">2 · Approver</div>
                  Dept Endorsement<br><span class="text-[9px] opacity-70">No stock change</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 3 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-amber-700/50 border border-amber-400/40 text-amber-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-amber-300 mb-0.5">3 · Store</div>
                  Stock Check<br><span class="text-[9px] opacity-70">Full/Partial/None</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 4 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-emerald-700/50 border border-emerald-400/40 text-emerald-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-emerald-300 mb-0.5">4 · Store</div>
                  Store Issue Voucher<br><span class="text-[9px] opacity-70">Stock deducted here only</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 5 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-purple-700/50 border border-purple-400/40 text-purple-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-purple-300 mb-0.5">5 · Procurement</div>
                  PR Created<br><span class="text-[9px] opacity-70">Shortage qty only</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 6 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-green-700/50 border border-green-400/40 text-green-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-green-300 mb-0.5">6 · Finance</div>
                  Budget Check<br><span class="text-[9px] opacity-70">Basic validation</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 7 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-cyan-700/50 border border-cyan-400/40 text-cyan-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-cyan-300 mb-0.5">7 · Procurement</div>
                  Route Decision<br><span class="text-[9px] opacity-70">RFQ/Direct/Emergency</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 8 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-slate-700/60 border border-slate-500/40 text-slate-300 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-slate-400 mb-0.5">8 · Procurement</div>
                  Quotation Review<br><span class="text-[9px] opacity-70">Price + Tech + Delivery</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 9 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-indigo-700/50 border border-indigo-400/40 text-indigo-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-indigo-300 mb-0.5">9 · Procurement</div>
                  Vendor Selected<br><span class="text-[9px] opacity-70">Traceable event</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 10 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-blue-600/60 border border-blue-400/50 text-blue-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-blue-300 mb-0.5">10 · Approver</div>
                  Purchase Approved<br><span class="text-[9px] opacity-70">Before PO commitment</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 11 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-teal-700/50 border border-teal-400/40 text-teal-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-teal-300 mb-0.5">11 · Procurement</div>
                  PO Issued<br><span class="text-[9px] opacity-70">Formal commitment</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 12 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-orange-700/50 border border-orange-400/40 text-orange-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-orange-300 mb-0.5">12 · Store</div>
                  Goods Receipt (GRN)<br><span class="text-[9px] opacity-70">Receipt ≠ Acceptance</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 13 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-rose-700/50 border border-rose-400/40 text-rose-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-rose-300 mb-0.5">13 · Inspector</div>
                  Inspection &amp; Acceptance<br><span class="text-[9px] opacity-70">Reject → Return to Vendor</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 14 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-emerald-700/60 border border-emerald-400/50 text-emerald-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-emerald-300 mb-0.5">14 · Store/Dept</div>
                  Route to Destination<br><span class="text-[9px] opacity-70">Stock/Dept/Asset/User</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 15 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-violet-700/50 border border-violet-400/40 text-violet-200 rounded-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-violet-300 mb-0.5">15 · Finance</div>
                  Invoice &amp; 3-Way Match<br><span class="text-[9px] opacity-70">PO vs GRN vs Invoice</span>
                </div>
              </div>
              <div class="flex items-center px-1 text-slate-500">▸</div>

              <!-- Step 16 -->
              <div class="flex flex-col items-center">
                <div class="px-2.5 py-1.5 bg-green-600/60 border border-green-400/50 text-green-200 rounded-r-lg text-center leading-tight">
                  <div class="font-bold text-[9px] uppercase text-green-300 mb-0.5">16 · Finance</div>
                  Payment &amp; Closure<br><span class="text-[9px] opacity-70">EFT / Cheque</span>
                </div>
              </div>

            </div>

            <!-- Route note -->
            <div class="mt-3 flex flex-wrap gap-3 text-[10px] text-slate-400">
              <span class="flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-emerald-500"></span> Fully in Stock → Steps 3→4→Done (no PR)</span>
              <span class="flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-amber-500"></span> Partial → Steps 3→4 (partial) + PR for shortage</span>
              <span class="flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-purple-500"></span> Service → Skip 3,4 → PR directly</span>
              <span class="flex items-center gap-1"><span class="w-2 h-2 rounded-full bg-red-500"></span> Emergency → Controlled exception — PO still required</span>
            </div>
          </div>
        </div>

        <!-- KPI Grid -->
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div class="bg-white p-5 rounded-2xl border border-slate-200/80 card-shadow">
            <span class="text-xs font-semibold text-slate-500 uppercase">Requirements Raised</span>
            <div class="text-2xl font-bold text-slate-900 mt-2">${reqs.length}</div>
            <p class="text-xs text-blue-600 font-medium mt-1">Goods & Service Needs</p>
          </div>
          <div class="bg-white p-5 rounded-2xl border border-slate-200/80 card-shadow">
            <span class="text-xs font-semibold text-slate-500 uppercase">Purchase Requisitions</span>
            <div class="text-2xl font-bold text-slate-900 mt-2">${prs.length}</div>
            <p class="text-xs text-amber-600 font-medium mt-1">External Procurement</p>
          </div>
          <div class="bg-white p-5 rounded-2xl border border-slate-200/80 card-shadow">
            <span class="text-xs font-semibold text-slate-500 uppercase">Active Purchase Orders</span>
            <div class="text-2xl font-bold text-slate-900 mt-2">${pos.length}</div>
            <p class="text-xs text-emerald-600 font-medium mt-1">Confirmed Supplier Orders</p>
          </div>
          <div class="bg-white p-5 rounded-2xl border border-slate-200/80 card-shadow">
            <span class="text-xs font-semibold text-slate-500 uppercase">Warehouse Inventory</span>
            <div class="text-2xl font-bold text-slate-900 mt-2">Active</div>
            <p class="text-xs text-purple-600 font-medium mt-1">Live Stock Tracking</p>
          </div>
        </div>

        <!-- Recent Requirements & Quick Actions -->
        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="p-5 border-b border-slate-100 flex items-center justify-between">
            <h3 class="font-bold text-slate-900 text-base flex items-center gap-2">
              <i data-lucide="file-text" class="w-4 h-4 text-blue-600"></i> Active Requisitions & Pipeline
            </h3>
            <button onclick="App.navigate('requirements')" class="text-xs text-blue-600 font-semibold hover:underline">View All →</button>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">Req #</th>
                  <th class="px-5 py-3">Type</th>
                  <th class="px-5 py-3">Department</th>
                  <th class="px-5 py-3">Title & Purpose</th>
                  <th class="px-5 py-3">Status</th>
                  <th class="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${reqs.length === 0 ? `<tr><td colspan="6" class="p-8 text-center text-slate-400">No requirements raised yet.</td></tr>` : reqs.slice(0, 5).map(r => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3 font-mono font-bold text-blue-600">${r.requirement_number}</td>
                    <td class="px-5 py-3"><span class="px-2 py-0.5 rounded text-[11px] font-semibold ${r.requirement_type === 'Service' ? 'bg-purple-100 text-purple-800' : 'bg-blue-100 text-blue-800'}">${r.requirement_type}</span></td>
                    <td class="px-5 py-3 font-medium text-slate-900">${r.department_name}</td>
                    <td class="px-5 py-3 text-xs max-w-xs truncate">${r.title}</td>
                    <td class="px-5 py-3">${this.getStatusBadge(r.status)}</td>
                    <td class="px-5 py-3 text-right">
                      <button onclick="App.viewRequirementDetail(${r.id})" class="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg">View</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  // ------------------------------------------------------------------------
  // 1. REQUIREMENTS VIEW (Point 1: Requirement != Procurement)
  // ------------------------------------------------------------------------
  async renderRequirements(container, params = {}) {
    const reqs = await API.getRequirements(params.status || '');

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
              <i data-lucide="file-text" class="w-6 h-6 text-blue-600"></i> Department Requirements
            </h2>
            <p class="text-sm text-slate-500">Raise requirements for goods or services. Availability is checked before initiating external procurement.</p>
          </div>
          <button onclick="App.openRaiseRequirementModal()" class="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2.5 rounded-xl text-sm font-semibold shadow-sm transition">
            <i data-lucide="plus" class="w-4 h-4"></i> Raise Requirement
          </button>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">Requirement #</th>
                  <th class="px-5 py-3">Type</th>
                  <th class="px-5 py-3">Department</th>
                  <th class="px-5 py-3">Items / Services</th>
                  <th class="px-5 py-3">Priority</th>
                  <th class="px-5 py-3">Status</th>
                  <th class="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${reqs.length === 0 ? `<tr><td colspan="7" class="p-8 text-center text-slate-400">No requirements recorded.</td></tr>` : reqs.map(r => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3.5 font-mono font-bold text-blue-600">${r.requirement_number}</td>
                    <td class="px-5 py-3.5"><span class="px-2 py-0.5 rounded text-[11px] font-bold ${r.requirement_type === 'Service' ? 'bg-purple-100 text-purple-800' : 'bg-blue-100 text-blue-800'}">${r.requirement_type}</span></td>
                    <td class="px-5 py-3.5 font-medium text-slate-900">${r.department_name}</td>
                    <td class="px-5 py-3.5 text-xs text-slate-500 max-w-xs truncate">${r.items ? r.items.map(i => `${i.item_name} (${i.requested_quantity})`).join(', ') : r.title}</td>
                    <td class="px-5 py-3.5">${this.getPriorityBadge(r.priority)}</td>
                    <td class="px-5 py-3.5">${this.getStatusBadge(r.status)}</td>
                    <td class="px-5 py-3.5 text-right space-x-1">
                      <button onclick="App.viewRequirementDetail(${r.id})" class="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg">View Details</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  // ------------------------------------------------------------------------
  // REQUIREMENT DETAIL & WORKFLOW MODAL
  // ------------------------------------------------------------------------
  async viewRequirementDetail(reqId) {
    try {
      const r = await API.getRequirement(reqId);
      const isApprover = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Department Head');
      const isStore = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Store Manager');

      const content = `
        <div class="space-y-6">
          <div class="flex items-center justify-between pb-3 border-b border-slate-100">
            <div>
              <div class="flex items-center gap-2">
                <span class="font-mono font-bold text-blue-600 text-lg">${r.requirement_number}</span>
                <span class="px-2 py-0.5 rounded text-xs font-bold ${r.requirement_type === 'Service' ? 'bg-purple-100 text-purple-800' : 'bg-blue-100 text-blue-800'}">${r.requirement_type}</span>
                ${this.getStatusBadge(r.status)}
              </div>
              <p class="text-xs text-slate-400 mt-1">${r.department_name} • Requested by ${r.requester_name}</p>
            </div>
            <button onclick="App.closeModal()" class="text-slate-400 hover:text-slate-600"><i data-lucide="x" class="w-5 h-5"></i></button>
          </div>

          <div class="bg-slate-50 p-4 rounded-xl border border-slate-200 text-xs space-y-1">
            <span class="font-bold text-slate-700 block">${r.title}</span>
            <p class="text-slate-600">${r.purpose}</p>
          </div>

          <!-- Items Table with Stock Check Analysis -->
          <div class="space-y-2">
            <h4 class="text-xs font-bold text-slate-500 uppercase tracking-wider">Requested Line Items & Stock Availability</h4>
            <div class="border border-slate-200 rounded-xl overflow-hidden">
              <table class="w-full text-xs text-left">
                <thead class="bg-slate-50 text-slate-400 uppercase font-semibold border-b border-slate-100">
                  <tr>
                    <th class="px-4 py-2">Item / Service</th>
                    <th class="px-4 py-2">Requested</th>
                    <th class="px-4 py-2">Warehouse Stock</th>
                    <th class="px-4 py-2">Store Issue Qty</th>
                    <th class="px-4 py-2">Procure Shortage</th>
                    <th class="px-4 py-2">Status</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                  ${r.items.map(it => `
                    <tr>
                      <td class="px-4 py-2.5 font-bold text-slate-800">${it.item_name}</td>
                      <td class="px-4 py-2.5 font-semibold">${it.requested_quantity} ${it.unit_of_measurement}</td>
                      <td class="px-4 py-2.5 font-bold text-blue-600">${it.item_type === 'SERVICE' ? 'N/A (Service)' : it.current_warehouse_stock}</td>
                      <td class="px-4 py-2.5 font-bold text-emerald-600">${it.store_issue_quantity || 0}</td>
                      <td class="px-4 py-2.5 font-bold ${it.procure_quantity > 0 ? 'text-purple-600' : 'text-slate-400'}">${it.procure_quantity || 0}</td>
                      <td class="px-4 py-2.5 text-[11px] font-medium">${it.fulfillment_status}</td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>

          <!-- Workflow Action Triggers -->
          <div class="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-3">
            <h4 class="text-xs font-bold text-slate-700 uppercase tracking-wider">Workflow Stage Actions</h4>
            <div class="flex flex-wrap gap-2">
              ${r.status === 'Submitted' && isApprover ? `
                <button onclick="App.approveRequirementDept(${r.id})" class="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  ✓ Endorse Requirement (Dept Head)
                </button>
              ` : ''}

              ${(r.status === 'Dept Approved' || r.status === 'Submitted') && isStore ? `
                <button onclick="App.runStockCheck(${r.id})" class="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  🔍 Perform Store Stock Check
                </button>
              ` : ''}

              ${(r.status.includes('Stock Checked') || r.status.includes('Partially')) && isStore && r.items.some(i => i.store_issue_quantity > 0 && i.fulfillment_status !== 'Fulfilled from Store') ? `
                <button onclick="App.executeStoreIssueDialog(${r.id})" class="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  📦 Execute Store Issue Voucher
                </button>
              ` : ''}

              ${(r.status.includes('Stock Checked') || r.status.includes('Store')) && r.items.some(i => i.procure_quantity > 0) && (!r.linked_prs || r.linked_prs.length === 0) ? `
                <button onclick="App.generatePRDialog(${r.id})" class="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  📝 Create Purchase Requisition (PR for Shortage)
                </button>
              ` : ''}
            </div>
          </div>

          ${r.linked_prs && r.linked_prs.length > 0 ? `
            <div class="p-3 bg-purple-50 rounded-xl border border-purple-200 text-xs text-purple-900 flex items-center justify-between">
              <div>Linked PR: <strong>${r.linked_prs[0].pr_number}</strong> (${r.linked_prs[0].procurement_route}) • Status: <strong>${r.linked_prs[0].status}</strong></div>
              <button onclick="App.closeModal(); App.viewPRDetail(${r.linked_prs[0].id})" class="text-purple-700 underline font-bold">Open PR →</button>
            </div>
          ` : ''}
        </div>
      `;
      this.openModal(content);
      lucide.createIcons();
    } catch (err) {
      this.showToast(`Error: ${err.message}`, 'danger');
    }
  },

  async approveRequirementDept(reqId) {
    try {
      await API.deptApproveRequirement(reqId, { action: 'APPROVE', notes: 'Endorsed by Department Head.' });
      this.showToast('Requirement endorsed! Sent to Store for stock check.', 'success');
      this.viewRequirementDetail(reqId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async runStockCheck(reqId) {
    try {
      const res = await API.performStockCheck(reqId);
      this.showToast(`Stock check finished: ${res.status}`, 'info');
      this.viewRequirementDetail(reqId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async executeStoreIssueDialog(reqId) {
    const r = await API.getRequirement(reqId);
    const recipient = prompt("Enter recipient's name who received the goods from Store:", r.requester_name);
    if (!recipient) return;

    const itemsToIssue = r.items.filter(i => i.store_issue_quantity > 0).map(i => ({
      requirement_item_id: i.id,
      item_id: i.item_id,
      item_name: i.item_name,
      quantity_issued: i.store_issue_quantity,
      unit_of_measurement: i.unit_of_measurement
    }));

    try {
      const res = await API.executeStoreIssue(reqId, {
        requirement_id: reqId,
        recipient_name: recipient,
        items: itemsToIssue,
        notes: 'Store issue completed. Inventory stock decremented.'
      });
      this.showToast(`Store Issue ${res.issue_number} executed successfully! Stock deducted.`, 'success');
      this.viewRequirementDetail(reqId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async generatePRDialog(reqId) {
    const route = prompt("Choose Procurement Route ('Standard RFQ', 'Direct Purchase', 'Emergency Purchase', 'Existing Contract'):", "Standard RFQ");
    if (!route) return;

    try {
      const res = await API.createPRForShortage(reqId, route, "External procurement for requirement shortage.");
      this.showToast(`Purchase Requisition ${res.pr_number} generated! Awaiting budget check.`, 'success');
      this.viewRequirementDetail(reqId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // ------------------------------------------------------------------------
  // 2. PURCHASE REQUISITIONS & VENDOR SELECTION VIEW (Point 5, 6, 7, 8, 9, 10)
  // ------------------------------------------------------------------------
  async renderPurchaseRequisitions(container) {
    const prs = await API.getPRs();

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="layers" class="w-6 h-6 text-purple-600"></i> Purchase Requisitions (PR)
          </h2>
          <p class="text-sm text-slate-500">Formal requests to procure externally. Handles budget checks, route selection, and quotation evaluation.</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">PR Number</th>
                  <th class="px-5 py-3">Department</th>
                  <th class="px-5 py-3">Route</th>
                  <th class="px-5 py-3">Est. Amount</th>
                  <th class="px-5 py-3">Budget Checked</th>
                  <th class="px-5 py-3">Selected Vendor</th>
                  <th class="px-5 py-3">Status</th>
                  <th class="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${prs.length === 0 ? `<tr><td colspan="8" class="p-8 text-center text-slate-400">No Purchase Requisitions active.</td></tr>` : prs.map(p => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3.5 font-mono font-bold text-purple-700">${p.pr_number}</td>
                    <td class="px-5 py-3.5 font-medium text-slate-800">${p.department_name}</td>
                    <td class="px-5 py-3.5"><span class="px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-700">${p.procurement_route}</span></td>
                    <td class="px-5 py-3.5 font-bold text-slate-900">$${(p.total_estimated_amount || 0).toFixed(2)}</td>
                    <td class="px-5 py-3.5">${p.budget_checked ? '<span class="text-emerald-600 font-bold">✓ Approved</span>' : '<span class="text-amber-600 font-bold">⏳ Pending</span>'}</td>
                    <td class="px-5 py-3.5 text-xs text-slate-700 font-medium">${p.selected_vendor_name || 'None'}</td>
                    <td class="px-5 py-3.5">${this.getStatusBadge(p.status)}</td>
                    <td class="px-5 py-3.5 text-right">
                      <button onclick="App.viewPRDetail(${p.id})" class="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg">Review PR</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async viewPRDetail(prId) {
    try {
      const p = await API.getPR(prId);
      const isFinance = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Finance Officer');
      const isAdmin = this.currentUser && this.currentUser.role === 'Admin';
      const isVendor = this.currentUser && this.currentUser.role === 'Vendor';

      const content = `
        <div class="space-y-6">
          <div class="flex items-center justify-between pb-3 border-b border-slate-100">
            <div>
              <div class="flex items-center gap-2">
                <span class="font-mono font-bold text-purple-700 text-lg">${p.pr_number}</span>
                <span class="px-2 py-0.5 rounded bg-slate-100 text-slate-800 text-xs font-bold">${p.procurement_route}</span>
                ${this.getStatusBadge(p.status)}
              </div>
              <p class="text-xs text-slate-400 mt-1">${p.department_name} • Est. Cost: $${p.total_estimated_amount.toFixed(2)}</p>
            </div>
            <button onclick="App.closeModal()" class="text-slate-400 hover:text-slate-600"><i data-lucide="x" class="w-5 h-5"></i></button>
          </div>

          <!-- PR Items -->
          <div class="border border-slate-200 rounded-xl overflow-hidden text-xs">
            <table class="w-full text-left">
              <thead class="bg-slate-50 text-slate-400 uppercase font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-4 py-2">Item to Procure</th>
                  <th class="px-4 py-2">Quantity</th>
                  <th class="px-4 py-2">Destination Type</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${p.items.map(it => `
                  <tr>
                    <td class="px-4 py-2.5 font-bold text-slate-800">${it.item_name}</td>
                    <td class="px-4 py-2.5 font-semibold">${it.quantity} ${it.unit_of_measurement}</td>
                    <td class="px-4 py-2.5"><span class="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-50 text-blue-700">${it.destination_type}</span></td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>

          <!-- Workflow Buttons: Budget Check, Quotations, Selection, Approval, PO -->
          <div class="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-3">
            <h4 class="text-xs font-bold text-slate-700 uppercase tracking-wider">Requisition Milestones</h4>
            <div class="flex flex-wrap gap-2">
              ${!p.budget_checked && isFinance ? `
                <button onclick="App.budgetCheckDialog(${p.id})" class="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  💰 Perform Budget Validation (Finance)
                </button>
              ` : ''}

              ${p.budget_checked && isAdmin && p.status !== 'Vendor Selected' && p.status !== 'Purchase Approved' && p.status !== 'PO Issued' ? `
                <button onclick="App.openVendorQuoteSubmitDialog(${p.id})" class="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  + Enter Vendor Quotation
                </button>
              ` : ''}

              ${p.quotations && p.quotations.length > 0 && isAdmin && p.status !== 'Vendor Selected' && p.status !== 'Purchase Approved' && p.status !== 'PO Issued' ? `
                <button onclick="App.openSelectVendorDialog(${p.id})" class="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  🏢 Select Winning Vendor
                </button>
              ` : ''}

              ${p.status === 'Vendor Selected' && (isAdmin || isFinance) ? `
                <button onclick="App.approvePurchaseDialog(${p.id})" class="px-4 py-2 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-semibold shadow-sm">
                  ✓ Grant Purchase Approval
                </button>
              ` : ''}

              ${p.status === 'Purchase Approved' && isAdmin ? `
                <button onclick="App.issuePODialog(${p.id})" class="px-4 py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white rounded-xl text-xs font-semibold shadow-md">
                  📄 Issue Purchase Order (PO)
                </button>
              ` : ''}
            </div>
          </div>

          <!-- Quotations Received -->
          ${p.quotations && p.quotations.length > 0 ? `
            <div class="space-y-2">
              <h4 class="text-xs font-bold text-slate-700 uppercase tracking-wider">Submitted Quotations</h4>
              <div class="space-y-2">
                ${p.quotations.map(q => `
                  <div class="p-3 bg-white rounded-xl border border-slate-200 flex items-center justify-between text-xs">
                    <div>
                      <span class="font-bold text-slate-900">${q.vendor_name}</span>
                      <span class="text-slate-500 ml-2">Total: <strong>$${q.proposed_total_price.toFixed(2)}</strong></span>
                      <span class="text-slate-400 ml-2">(${q.estimated_delivery_days} days)</span>
                      <span class="ml-2 font-mono text-[10px] bg-slate-100 px-1 rounded">${q.technical_compliance}</span>
                    </div>
                    <span class="px-2 py-0.5 rounded text-[10px] font-bold ${q.status === 'Selected' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}">${q.status}</span>
                  </div>
                `).join('')}
              </div>
            </div>
          ` : ''}

          ${p.purchase_order ? `
            <div class="p-3 bg-emerald-50 rounded-xl border border-emerald-200 text-xs text-emerald-900 flex items-center justify-between">
              <div>Official Purchase Order Generated: <strong>${p.purchase_order.po_number}</strong> • Status: <strong>${p.purchase_order.order_status}</strong></div>
              <button onclick="App.closeModal(); App.viewPODetail(${p.purchase_order.id})" class="text-emerald-700 underline font-bold">Open PO →</button>
            </div>
          ` : ''}
        </div>
      `;
      this.openModal(content);
      lucide.createIcons();
    } catch (err) {
      this.showToast(err.message, 'danger');
    }
  },

  async budgetCheckDialog(prId) {
    try {
      await API.performBudgetCheck(prId, { action: 'APPROVE', notes: 'Budget validated against departmental funds.' });
      this.showToast('Budget check approved by Finance!', 'success');
      this.viewPRDetail(prId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async openVendorQuoteSubmitDialog(prId) {
    const price = prompt('Enter proposed unit price ($):', '12.00');
    if (!price) return;
    const days = prompt('Enter estimated delivery lead time (days):', '2');
    if (!days) return;

    try {
      await API.submitPRQuotation(prId, {
        pr_id: prId,
        proposed_unit_price: parseFloat(price),
        estimated_delivery_days: parseInt(days),
        technical_compliance: 'COMPLIANT',
        comments: 'Competitive quotation submitted.'
      });
      this.showToast('Quotation recorded successfully!', 'success');
      this.viewPRDetail(prId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async openSelectVendorDialog(prId) {
    const p = await API.getPR(prId);
    if (!p.quotations || p.quotations.length === 0) return;
    const q = p.quotations[0];
    const rationale = prompt(`Select ${q.vendor_name} ($${q.proposed_total_price.toFixed(2)})? Enter selection rationale:`, "Best price and lead time.");
    if (!rationale) return;

    try {
      await API.selectVendor(prId, {
        selected_vendor_id: q.vendor_id,
        selected_quotation_id: q.id,
        selection_rationale: rationale
      });
      this.showToast(`Vendor ${q.vendor_name} selected! Ready for Purchase Approval.`, 'success');
      this.viewPRDetail(prId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async approvePurchaseDialog(prId) {
    try {
      await API.approvePurchase(prId, { action: 'APPROVE', notes: 'Purchase expenditure authorized.' });
      this.showToast('Purchase Approved! Ready to issue Purchase Order.', 'success');
      this.viewPRDetail(prId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async issuePODialog(prId) {
    try {
      const res = await API.issuePOFromPR(prId, { pr_id: prId, notes: 'PO dispatched to supplier.' });
      this.showToast(`Official PO ${res.po_number} issued to supplier!`, 'success');
      this.viewPRDetail(prId);
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // ------------------------------------------------------------------------
  // 3. PURCHASE ORDERS VIEW (Point 10 & 11)
  // ------------------------------------------------------------------------
  async renderPurchaseOrders(container) {
    const pos = await API.getPurchaseOrders();
    const isVendor = this.currentUser && this.currentUser.role === 'Vendor';
    const isStore = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Store Manager');

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="shopping-cart" class="w-6 h-6 text-teal-600"></i> Purchase Orders (PO)
          </h2>
          <p class="text-sm text-slate-500">Official commitments dispatched to suppliers following purchase approval.</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">PO Number</th>
                  <th class="px-5 py-3">Vendor</th>
                  <th class="px-5 py-3">Department</th>
                  <th class="px-5 py-3">Total Amount</th>
                  <th class="px-5 py-3">Order Status</th>
                  <th class="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${pos.length === 0 ? `<tr><td colspan="6" class="p-8 text-center text-slate-400">No purchase orders found.</td></tr>` : pos.map(p => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3.5 font-mono font-bold text-teal-700">${p.po_number}</td>
                    <td class="px-5 py-3.5 font-medium text-slate-800">${p.vendor_name}</td>
                    <td class="px-5 py-3.5 text-xs text-slate-500">${p.department_name}</td>
                    <td class="px-5 py-3.5 font-bold text-slate-900">$${p.total_amount.toFixed(2)}</td>
                    <td class="px-5 py-3.5">${this.getPOStatusBadge(p.order_status)}</td>
                    <td class="px-5 py-3.5 text-right space-x-1">
                      ${isVendor && p.order_status === 'Issued to Vendor' ? `
                        <button onclick="App.vendorAcceptPO(${p.id})" class="px-2.5 py-1 bg-blue-600 text-white rounded-lg text-xs font-semibold">Accept PO</button>
                      ` : ''}
                      ${isStore && (p.order_status === 'In Fulfillment' || p.order_status === 'Delivered') ? `
                        <button onclick="App.openReceiveGoodsDialog(${p.id})" class="px-2.5 py-1 bg-emerald-600 text-white rounded-lg text-xs font-semibold">📦 Receive Goods (GRN)</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async vendorAcceptPO(poId) {
    try {
      await API.updatePOStatus(poId, { order_status: 'In Fulfillment', notes: 'Vendor accepted order and initiated fulfillment.' });
      this.showToast('PO accepted by vendor!', 'success');
      this.navigate('purchase-orders');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async openReceiveGoodsDialog(poId) {
    const po = await API.getPurchaseOrder(poId);
    const delivNote = prompt('Enter Carrier Tracking or Delivery Note Number:', 'DEL-88219');
    if (!delivNote) return;

    const items = po.items.map(it => ({
      po_item_id: it.id,
      item_name: it.item_name,
      quantity_received: it.quantity
    }));

    try {
      const res = await API.createGoodsReceipt({
        po_id: poId,
        delivery_note_number: delivNote,
        items
      });
      this.showToast(`Goods Receipt ${res.receipt_number} logged! Ready for technical inspection.`, 'success');
      this.navigate('goods-receipts');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // ------------------------------------------------------------------------
  // 4. GOODS RECEIPT & INSPECTION VIEW (Point 12, 13, 14)
  // ------------------------------------------------------------------------
  async renderGoodsReceipts(container) {
    const receipts = await API.getReceipts();
    const isInspector = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Technical Inspector');

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="package-check" class="w-6 h-6 text-emerald-600"></i> Goods Receipt & Quality Inspection
          </h2>
          <p class="text-sm text-slate-500">Receiving does not mean acceptance. Goods are inspected and routed to Store Stock, Department Direct, or Asset Register.</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">GRN #</th>
                  <th class="px-5 py-3">PO Number</th>
                  <th class="px-5 py-3">Vendor</th>
                  <th class="px-5 py-3">Received By</th>
                  <th class="px-5 py-3">Inspection Status</th>
                  <th class="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${receipts.length === 0 ? `<tr><td colspan="6" class="p-8 text-center text-slate-400">No goods receipt records.</td></tr>` : receipts.map(r => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3.5 font-mono font-bold text-emerald-700">${r.receipt_number}</td>
                    <td class="px-5 py-3.5 font-mono text-slate-700">${r.po_number}</td>
                    <td class="px-5 py-3.5 font-medium text-slate-800">${r.vendor_name}</td>
                    <td class="px-5 py-3.5 text-xs text-slate-500">${r.receiver_name}</td>
                    <td class="px-5 py-3.5"><span class="px-2 py-0.5 rounded text-[11px] font-bold ${r.overall_status.includes('Accepted') ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}">${r.overall_status}</span></td>
                    <td class="px-5 py-3.5 text-right">
                      ${r.overall_status === 'Pending Inspection' && isInspector ? `
                        <button onclick="App.inspectGoodsDialog(${r.id})" class="px-3 py-1 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold">🔍 Inspect Consignment</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async inspectGoodsDialog(receiptId) {
    const receipts = await API.getReceipts();
    const gr = receipts.find(r => r.id === receiptId);
    if (!gr) return;

    const inspItems = gr.items.map(it => ({
      receipt_item_id: it.id,
      quantity_accepted: it.quantity_received,
      quantity_rejected: 0,
      destination_type: 'Store Stock',
      rejection_reason: ''
    }));

    try {
      const res = await API.inspectGoods(receiptId, {
        receipt_id: receiptId,
        items: inspItems,
        technical_certification_notes: 'Goods verified against technical standards. Accepted and routed.'
      });
      this.showToast(`Inspection completed: ${res.overall_status}. Stock updated accordingly.`, 'success');
      this.navigate('goods-receipts');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // ------------------------------------------------------------------------
  // 5. INVOICES & 3-WAY MATCHING (Point 15)
  // ------------------------------------------------------------------------
  async renderInvoices(container) {
    const invoices = await API.getInvoices();
    const isFinance = this.currentUser && (this.currentUser.role === 'Admin' || this.currentUser.role === 'Finance Officer');

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="receipt" class="w-6 h-6 text-indigo-600"></i> Invoices & 3-Way Match Settlement
          </h2>
          <p class="text-sm text-slate-500">Finance verifies vendor invoices against Purchase Orders and Goods Receipts before payment release.</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200/80 card-shadow overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm text-slate-600">
              <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
                <tr>
                  <th class="px-5 py-3">Invoice #</th>
                  <th class="px-5 py-3">PO Number</th>
                  <th class="px-5 py-3">Vendor</th>
                  <th class="px-5 py-3">Amount</th>
                  <th class="px-5 py-3">3-Way Match</th>
                  <th class="px-5 py-3">Payment Status</th>
                  <th class="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${invoices.length === 0 ? `<tr><td colspan="7" class="p-8 text-center text-slate-400">No invoices submitted.</td></tr>` : invoices.map(i => `
                  <tr class="hover:bg-slate-50/80 transition">
                    <td class="px-5 py-3.5 font-mono font-bold text-indigo-700">${i.invoice_number}</td>
                    <td class="px-5 py-3.5 font-mono text-slate-700">${i.po_number}</td>
                    <td class="px-5 py-3.5 font-medium text-slate-800">${i.vendor_name}</td>
                    <td class="px-5 py-3.5 font-bold text-slate-900">$${i.invoice_amount.toFixed(2)}</td>
                    <td class="px-5 py-3.5"><span class="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-100 text-emerald-800">${i.three_way_match_status}</span></td>
                    <td class="px-5 py-3.5"><span class="px-2 py-0.5 rounded text-[11px] font-bold ${i.payment_status === 'Paid' ? 'bg-teal-100 text-teal-800' : 'bg-amber-100 text-amber-800'}">${i.payment_status}</span></td>
                    <td class="px-5 py-3.5 text-right space-x-1">
                      ${i.payment_status === 'Pending Approval' && isFinance ? `
                        <button onclick="App.approveInvoicePaymentDialog(${i.id})" class="px-2.5 py-1 bg-blue-600 text-white rounded-lg text-xs font-semibold">Approve Payment</button>
                      ` : ''}
                      ${i.payment_status === 'Approved for Payment' && isFinance ? `
                        <button onclick="App.processPaymentDialog(${i.id})" class="px-2.5 py-1 bg-emerald-600 text-white rounded-lg text-xs font-semibold">💳 Release Payment</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async approveInvoicePaymentDialog(invId) {
    try {
      await API.approveInvoicePayment(invId, { action: 'APPROVE', notes: '3-way match verified. Approved for payment release.' });
      this.showToast('Invoice approved for payment!', 'success');
      this.navigate('invoices');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  async processPaymentDialog(invId) {
    try {
      const res = await API.processPayment({ invoice_id: invId, payment_method: 'Electronic Bank Transfer', notes: 'Payment transferred. Requisition closed.' });
      this.showToast(`Payment ${res.payment_reference} remitted! Requisition fully closed.`, 'success');
      this.navigate('invoices');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // ------------------------------------------------------------------------
  // REVISED LIVE DEMONSTRATION WORKFLOW RUNNER (Point 18, 4 & 17)
  // ------------------------------------------------------------------------
  openWorkflowTourModal() {
    const content = `
      <div class="space-y-5">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <div>
            <h3 class="font-bold text-lg text-slate-900 flex items-center gap-2">
              <i data-lucide="play-circle" class="w-5 h-5 text-emerald-600"></i> Comprehensive End-to-End Workflow Demonstration
            </h3>
            <p class="text-xs text-slate-400">Executing Revised 16-Step Chain: Requirement ➔ Stock Check ➔ Store Issue ➔ PR ➔ Budget ➔ Route ➔ Quotes ➔ Vendor Select ➔ Purchase Approval ➔ PO ➔ GRN ➔ Inspect ➔ Destination ➔ Invoice ➔ 3-Way Match ➔ Payment</p>
          </div>
          <button onclick="App.closeModal()" class="text-slate-400 hover:text-slate-600"><i data-lucide="x" class="w-5 h-5"></i></button>
        </div>

        <div class="bg-slate-50 p-4 rounded-xl border border-slate-200 text-xs space-y-2">
          <div class="font-bold text-slate-800">Test Scenario (Partial Fulfilment — Point 4):</div>
          <p class="text-slate-600 leading-relaxed">
            Sports Coach raises requirement for <strong>20 Footballs</strong>. System checks stock and finds <strong>12 available</strong>.
            The system executes a Store Issue for 12 (stock deducted by Store Issue only — not on approval) and
            initiates external procurement for only the remaining <strong>8 shortage</strong>.
          </p>
          <div class="grid grid-cols-3 gap-2 mt-2 text-[10px]">
            <div class="bg-blue-50 border border-blue-200 rounded-lg p-2 text-blue-800"><strong>Requirement:</strong> 20 Footballs</div>
            <div class="bg-emerald-50 border border-emerald-200 rounded-lg p-2 text-emerald-800"><strong>Store Issue:</strong> 12 (from stock)</div>
            <div class="bg-purple-50 border border-purple-200 rounded-lg p-2 text-purple-800"><strong>PR Qty:</strong> 8 only (shortage)</div>
          </div>
          <div class="mt-2 p-2 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 text-[10px]">
            <strong>Service route also demonstrated:</strong> No stock check → PR directly → Service completion → Invoice → Payment
          </div>
        </div>

        <div id="tour-steps-box" class="space-y-2 text-xs max-h-72 overflow-y-auto">
          <div class="p-2.5 bg-slate-100 rounded-lg text-slate-500">Ready to execute live revised business chain. Click "Start Live Run" below.</div>
        </div>

        <div class="flex justify-between items-center pt-3 border-t border-slate-100">
          <span class="text-xs text-slate-400">Executes across all distinguished roles with real DB transactions.</span>
          <button onclick="App.runLiveWorkflowDemo()" id="run-tour-btn" class="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-xl shadow-md transition flex items-center gap-2">
            <i data-lucide="play" class="w-4 h-4"></i> Start Live Run
          </button>
        </div>
      </div>
    `;
    this.openModal(content);
    lucide.createIcons();
  },

  async runLiveWorkflowDemo() {
    const box = document.getElementById('tour-steps-box');
    const btn = document.getElementById('run-tour-btn');
    btn.disabled = true;
    btn.innerHTML = `<div class="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div> Running...`;
    box.innerHTML = '';

    const logStep = (stepNum, text, success = true) => {
      const d = document.createElement('div');
      d.className = `p-2.5 rounded-lg border text-xs flex items-start gap-2 ${success ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-red-50 border-red-200 text-red-900'}`;
      d.innerHTML = `<span class="font-bold shrink-0">Step ${stepNum}:</span><span>${text}</span>`;
      box.appendChild(d);
      box.scrollTop = box.scrollHeight;
    };

    try {
      // 1. Staff raises Requirement for 20 Footballs
      await API.login('sports.coach', 'coach123');
      const reqRes = await API.createRequirement({
        department_id: 5,
        requirement_type: 'Goods',
        title: 'PU Match Footballs for Upcoming Inter-School Tournament',
        purpose: 'Tournament training and match play equipment',
        priority: 'High',
        items: [{
          item_name: 'Football',
          requested_quantity: 20,
          unit_of_measurement: 'Pieces',
          estimated_unit_cost: 25.0,
          destination_type: 'Store Stock'
        }]
      });
      const reqId = reqRes.requirement_id;
      const reqNum = reqRes.requirement_number;
      logStep(1, `Sports Coach raised Requirement ${reqNum} for 20 Footballs. (Point 1: Does not assume purchase!)`);

      // 2. Department Head approves requirement
      await API.login('sports.head', 'head123');
      await API.deptApproveRequirement(reqId, { action: 'APPROVE', notes: 'Approved requirement for tournament.' });
      logStep(2, `Department Head endorsed requirement. (Point 3: Approval does NOT deduct stock!)`);

      // 3. Store checks stock
      await API.login('store.manager', 'store123');
      const checkRes = await API.performStockCheck(reqId);
      logStep(3, `Store checked warehouse stock: Found 12 Footballs available. (Point 2 & 4: 12 from store, 8 shortage!)`);

      // 4. Store executes Store Issue transaction for 12
      const issueRes = await API.executeStoreIssue(reqId, {
        requirement_id: reqId,
        recipient_name: 'Marcus Flint (PE Coach)',
        items: [{ item_id: 2, item_name: 'Football', quantity_issued: 12, unit_of_measurement: 'Pieces' }],
        notes: 'Warehouse issued 12 footballs from shelf stock.'
      });
      logStep(4, `Store executed Issue Voucher ${issueRes.issue_number}. 12 Footballs physically issued, stock decremented to 0. (Point 3)`);

      // 5. PR created for remaining 8 shortage
      const prRes = await API.createPRForShortage(reqId, 'Standard RFQ', 'Shortage of 8 footballs to complete requirement.');
      const prId = prRes.pr_id;
      const prNum = prRes.pr_number;
      logStep(5, `Purchase Requisition ${prNum} generated for remaining 8 footballs only! (Point 4 & 5)`);

      // 6. Finance checks budget
      await API.login('finance.officer', 'finance123');
      await API.performBudgetCheck(prId, { action: 'APPROVE', notes: 'Sports department budget verified ($15,000.00). Sufficient funds.' });
      logStep(6, `Finance Officer performed budget validation. (Point 7)`);

      // 7. Route selected (Standard RFQ)
      await API.login('admin', 'admin123');
      await API.selectProcurementRoute(prId, { procurement_route: 'Standard RFQ', justification: 'Competitive sports gear pricing.' });
      logStep(7, `Procurement route confirmed as 'Standard RFQ'. (Point 6)`);

      // 8. Vendor submits quotation
      await API.login('vendor.i', 'vendor123');
      await API.submitPRQuotation(prId, { pr_id: prId, proposed_unit_price: 24.0, estimated_delivery_days: 2, technical_compliance: 'COMPLIANT' });
      logStep(8, `Champion Sports Gear (Vendor I) submitted quotation ($24.00/unit). (Point 8)`);

      // 9. Vendor Selection identifiable
      await API.login('admin', 'admin123');
      const prInfo = await API.getPR(prId);
      const quote = prInfo.quotations[0];
      await API.selectVendor(prId, { selected_vendor_id: quote.vendor_id, selected_quotation_id: quote.id, selection_rationale: 'Lowest compliant bid.' });
      logStep(9, `Vendor Selection recorded: Champion Sports Gear selected. (Point 9)`);

      // 10. Purchase Approval before PO
      await API.approvePurchase(prId, { action: 'APPROVE', notes: 'Expenditure of $192.00 authorized.' });
      logStep(10, `Formal Purchase Approval granted by authorized approver. (Point 9 & 10)`);

      // 11. Issue PO
      const poRes = await API.issuePOFromPR(prId, { pr_id: prId, notes: 'Dispatched to supplier.' });
      const poId = poRes.po_id;
      const poNum = poRes.po_number;
      logStep(11, `Purchase Order ${poNum} issued to vendor. Sequence: Approved Purchase ➔ PO ➔ Vendor. (Point 10 & 11)`);

      // 12. Vendor accepts PO
      await API.login('vendor.i', 'vendor123');
      await API.updatePOStatus(poId, { order_status: 'In Fulfillment' });
      logStep(12, `Vendor accepted PO ${poNum} and packed consignment.`);

      // 13. Goods Receipt Note (GRN)
      await API.login('store.manager', 'store123');
      const grnRes = await API.createGoodsReceipt({
        po_id: poId,
        delivery_note_number: 'CHAMP-DEL-9912',
        items: [{ po_item_id: 1, item_name: 'Football', quantity_received: 8 }]
      });
      const grnId = grnRes.receipt_id;
      logStep(13, `Goods Receipt ${grnRes.receipt_number} logged at Gate 2. (Point 12: Receiving != Acceptance!)`);

      // 14. Technical Inspection & Acceptance (Point 14 & 13)
      await API.login('tech.inspector', 'inspect123');
      await API.inspectGoods(grnId, {
        receipt_id: grnId,
        items: [{ receipt_item_id: 1, quantity_accepted: 8, quantity_rejected: 0, destination_type: 'Store Stock' }],
        technical_certification_notes: 'All 8 footballs inspected. Pressure tested and accepted.'
      });
      logStep(14, `Technical Inspector certified 8 footballs accepted. Routed to 'Store Stock', replenishing inventory +8. (Point 13 & 14)`);

      // 15. Vendor submits invoice
      await API.login('vendor.i', 'vendor123');
      const invRes = await API.submitVendorInvoice({
        po_id: poId,
        receipt_id: grnId,
        invoice_number: 'INV-CHAMP-2026',
        invoice_amount: 192.00
      });
      const invId = invRes.invoice_id;
      logStep(15, `Vendor submitted Invoice INV-CHAMP-2026 for $192.00. (Point 15)`);

      // 16. Finance 3-way match & Payment Approval
      await API.login('finance.officer', 'finance123');
      await API.approveInvoicePayment(invId, { action: 'APPROVE', notes: 'PO vs Receipt vs Invoice 3-way match verified 100%.' });
      logStep(16, `Finance verified 3-Way Match (PO $192.00 == Invoice $192.00). Approved for payment. (Point 15)`);

      // 17. Payment Execution & Closure
      const payRes = await API.processPayment({ invoice_id: invId, payment_method: 'Electronic Bank Transfer', notes: 'Electronic bank wire remitted.' });
      logStep(17, `Payment ${payRes.payment_reference} ($192.00) transferred. PO and Requirement closed as COMPLETED! (Point 15 & 18)`);

      btn.disabled = false;
      btn.innerHTML = `<i data-lucide="check-circle" class="w-4 h-4"></i> Run Demo Again`;
      lucide.createIcons();
      this.showToast('Revised 16-Step Flow Executed 100% Successfully!', 'success');
    } catch (err) {
      logStep('ERR', `Error during run: ${err.message}`, false);
      btn.disabled = false;
      btn.innerHTML = `<i data-lucide="play" class="w-4 h-4"></i> Retry Run`;
      lucide.createIcons();
    }
  },

  // Helpers & Modals
  openRaiseRequirementModal() {
    const depts = [{ id: 1, name: 'IT' }, { id: 2, name: 'Academics' }, { id: 5, name: 'Sports' }, { id: 6, name: 'Science Lab' }];
    const content = `
      <div class="space-y-4">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <h3 class="font-bold text-base text-slate-900">Raise Department Requirement</h3>
          <button onclick="App.closeModal()" class="text-slate-400 hover:text-slate-600"><i data-lucide="x" class="w-5 h-5"></i></button>
        </div>
        <div class="bg-blue-50 p-3 rounded-xl border border-blue-200 text-xs text-blue-900">
          ℹ️ <strong>Note:</strong> Raising a requirement does not assume purchase. The system checks warehouse stock first.
        </div>
        <div>
          <label class="text-xs font-semibold text-slate-700 block mb-1">Requirement Type</label>
          <select id="new-req-type" class="w-full p-2.5 rounded-xl border border-slate-200 text-xs bg-slate-50">
            <option value="Goods">Goods (Physical Stockable / Non-Stockable Items)</option>
            <option value="Service">Service (Maintenance, Calibration, Printing - No Stock)</option>
          </select>
        </div>
        <div>
          <label class="text-xs font-semibold text-slate-700 block mb-1">Title</label>
          <input type="text" id="new-req-title" class="w-full p-2.5 rounded-xl border border-slate-200 text-xs" placeholder="e.g. HDMI Cables for IT Lab">
        </div>
        <div>
          <label class="text-xs font-semibold text-slate-700 block mb-1">Purpose & Justification</label>
          <textarea id="new-req-purpose" rows="2" class="w-full p-2.5 rounded-xl border border-slate-200 text-xs" placeholder="Describe the operational need..."></textarea>
        </div>
        <div class="grid grid-cols-2 gap-2">
          <div>
            <label class="text-xs font-semibold text-slate-700 block mb-1">Item / Service Name</label>
            <input type="text" id="new-req-item-name" class="w-full p-2 rounded-lg border border-slate-200 text-xs" placeholder="HDMI Cable / Football">
          </div>
          <div>
            <label class="text-xs font-semibold text-slate-700 block mb-1">Quantity Needed</label>
            <input type="number" id="new-req-qty" value="5" min="1" class="w-full p-2 rounded-lg border border-slate-200 text-xs font-bold">
          </div>
        </div>
        <div class="flex justify-end gap-2 pt-3 border-t border-slate-100">
          <button onclick="App.closeModal()" class="px-4 py-2 bg-slate-100 text-slate-700 text-xs font-semibold rounded-xl">Cancel</button>
          <button onclick="App.executeRaiseRequirement()" class="px-5 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-xl shadow-md">Submit Requirement</button>
        </div>
      </div>
    `;
    this.openModal(content);
    lucide.createIcons();
  },

  async executeRaiseRequirement() {
    const type = document.getElementById('new-req-type').value;
    const title = document.getElementById('new-req-title').value.trim();
    const purpose = document.getElementById('new-req-purpose').value.trim();
    const itemName = document.getElementById('new-req-item-name').value.trim();
    const qty = parseInt(document.getElementById('new-req-qty').value);

    if (!title || !itemName) {
      this.showToast('Please enter title and item name.', 'warning');
      return;
    }

    try {
      const res = await API.createRequirement({
        requirement_type: type,
        title,
        purpose,
        priority: 'Medium',
        items: [{
          item_name: itemName,
          requested_quantity: qty,
          item_type: type === 'Service' ? 'SERVICE' : 'STOCKABLE',
          unit_of_measurement: type === 'Service' ? 'Service' : 'Units',
          destination_type: type === 'Service' ? 'Service Completed' : 'Store Stock'
        }]
      });
      this.closeModal();
      this.showToast(`Requirement ${res.requirement_number} raised successfully!`, 'success');
      this.navigate('requirements');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // AI Assistant Tab
  async renderAIAssistant(container) {
    container.innerHTML = `
      <div class="max-w-4xl mx-auto space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="sparkles" class="w-6 h-6 text-blue-600"></i> AI Requirement & Fulfillment Assistant
          </h2>
          <p class="text-sm text-slate-500">Enter requirements in conversational English. AI determines if it is Goods or Services, audits live warehouse stock, and suggests store fulfillment vs shortage PR.</p>
        </div>
        <div class="bg-white p-6 rounded-2xl border border-slate-200/80 card-shadow space-y-4">
          <div class="flex items-center gap-2 text-xs">
            <span class="text-slate-400 font-semibold">Templates:</span>
            <button onclick="App.fillPrompt('We need 20 footballs for the upcoming sports tournament.')" class="text-blue-600 hover:underline">20 Footballs (Partial Store Issue)</button>
            <span>•</span>
            <button onclick="App.fillPrompt('We urgently need 5 HDMI cables for the IT computer lab by Friday.')" class="text-blue-600 hover:underline">5 HDMI Cables (4 in stock)</button>
            <span>•</span>
            <button onclick="App.fillPrompt('Need quarterly AC maintenance servicing for computer lab.')" class="text-blue-600 hover:underline">AC Maintenance (Service - No Stock)</button>
          </div>
          <textarea id="ai-prompt-input" rows="3" class="w-full p-4 rounded-xl border border-slate-200 text-sm focus:ring-2 focus:ring-blue-500 outline-none" placeholder="Describe what your department requires..."></textarea>
          <div class="flex justify-end">
            <button onclick="App.runAIAnalysis()" id="ai-analyze-btn" class="bg-blue-600 hover:bg-blue-700 text-white px-6 py-2.5 rounded-xl text-sm font-semibold shadow-md flex items-center gap-2">
              <i data-lucide="cpu" class="w-4 h-4"></i> Analyze Requirement Intelligence
            </button>
          </div>
        </div>
        <div id="ai-result-container" class="hidden space-y-4"></div>
      </div>
    `;
    lucide.createIcons();
  },

  fillPrompt(text) {
    const el = document.getElementById('ai-prompt-input');
    if (el) el.value = text;
  },

  async runAIAnalysis() {
    const text = document.getElementById('ai-prompt-input').value.trim();
    if (!text) return;
    const btn = document.getElementById('ai-analyze-btn');
    btn.disabled = true;
    btn.innerHTML = 'Analyzing...';

    try {
      const res = await API.analyzeAIRequest(text);
      this.renderAIResults(res);
    } catch (e) {
      this.showToast(e.message, 'danger');
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<i data-lucide="cpu" class="w-4 h-4"></i> Analyze Requirement Intelligence`;
      lucide.createIcons();
    }
  },

  renderAIResults(data) {
    const container = document.getElementById('ai-result-container');
    container.classList.remove('hidden');

    container.innerHTML = `
      <div class="bg-white p-6 rounded-2xl border border-slate-200 card-shadow space-y-4 text-xs">
        <div class="flex items-center justify-between pb-3 border-b border-slate-100">
          <div>
            <span class="font-bold text-slate-800 text-sm">AI Requirement Assessment: ${data.requirement_type}</span>
            <p class="text-slate-400">Department: ${data.department ? data.department.name : 'Identified from text'}</p>
          </div>
          <span class="px-2.5 py-1 rounded-full font-bold bg-blue-50 text-blue-700">${data.priority} Priority</span>
        </div>

        <div class="space-y-3">
          ${data.items.map(it => `
            <div class="p-3 bg-slate-50 rounded-xl border border-slate-200 space-y-2">
              <div class="flex justify-between font-bold text-slate-900 text-sm">
                <span>${it.item_name} (${it.requested_quantity} ${it.unit})</span>
                <span class="text-xs px-2 py-0.5 rounded font-bold ${it.strategy.includes('PARTIAL') ? 'bg-amber-100 text-amber-800' : (it.strategy.includes('STORE') ? 'bg-emerald-100 text-emerald-800' : 'bg-purple-100 text-purple-800')}">${it.strategy.replace('_', ' ')}</span>
              </div>
              <p class="text-slate-600">${it.action_description}</p>
              <div class="grid grid-cols-3 gap-2 text-[11px]">
                <div class="bg-white p-2 rounded border">Store Stock: <strong>${it.available_quantity}</strong></div>
                <div class="bg-white p-2 rounded border text-emerald-700">Store Issue Qty: <strong>${it.store_issue_quantity}</strong></div>
                <div class="bg-white p-2 rounded border text-purple-700">Procure Shortage: <strong>${it.procure_quantity}</strong></div>
              </div>
            </div>
          `).join('')}
        </div>

        <div class="p-3 bg-blue-50 rounded-xl border border-blue-100 text-blue-900 leading-relaxed">
          ${data.explanation}
        </div>

        <div class="pt-3 border-t border-slate-100 flex justify-end">
          <button onclick='App.submitAIAsRequirement(${JSON.stringify(data).replace(/'/g, "&#39;")})' class="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl font-semibold shadow-md">
            Submit as Official Requirement
          </button>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async submitAIAsRequirement(data) {
    try {
      const items = data.items.map(it => ({
        item_id: it.item_id,
        item_name: it.item_name,
        category: it.category || 'General',
        item_type: it.item_type || 'STOCKABLE',
        requested_quantity: it.requested_quantity,
        unit_of_measurement: it.unit || 'Units',
        destination_type: it.destination_type || 'Store Stock'
      }));

      const res = await API.createRequirement({
        department_id: data.department ? data.department.id : 1,
        requirement_type: data.requirement_type,
        title: data.raw_text.substring(0, 50),
        purpose: data.raw_text,
        priority: data.priority,
        items,
        raw_ai_text: data.raw_text,
        ai_analysis: data
      });
      this.showToast(`Requirement ${res.requirement_number} raised successfully!`, 'success');
      this.navigate('requirements');
    } catch (e) {
      this.showToast(e.message, 'danger');
    }
  },

  // Store Workbench & Inventory
  async renderStoreWorkbench(container) {
    const reqs = await API.getRequirements();
    // Show all requirements that need store action:
    // - Awaiting stock check (Submitted / Dept Approved)
    // - Stock checked but store issue not yet executed (partially fulfilled or stock checked)
    const pendingStockCheck = reqs.filter(r =>
      r.status === 'Dept Approved' ||
      r.status === 'Submitted' ||
      r.status === 'Stock Checked - Fully Available' ||
      r.status === 'Stock Checked - Partially Available' ||
      r.status === 'Stock Checked - Not Available' ||
      (r.status && r.status.startsWith('Stock Checked')) ||
      (r.status && r.status.startsWith('Partially'))
    );

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="clipboard-check" class="w-6 h-6 text-amber-600"></i> Store Stock Check & Issue Operations
          </h2>
          <p class="text-sm text-slate-500">Storekeeper validates store inventory and executes Store Issue Vouchers to physically deduct stock.</p>
        </div>

        <div class="bg-white rounded-2xl border border-slate-200 card-shadow overflow-hidden">
          <div class="p-5 border-b border-slate-100 flex items-center justify-between font-bold text-slate-900 text-base">
            Requirements Awaiting Stock Check / Store Issue (${pendingStockCheck.length})
          </div>
          <div class="divide-y divide-slate-100">
            ${pendingStockCheck.length === 0 ? `<div class="p-8 text-center text-slate-400">No requirements awaiting store operations.</div>` : pendingStockCheck.map(r => `
              <div class="p-5 hover:bg-slate-50/50 transition flex items-center justify-between">
                <div>
                  <div class="flex items-center gap-2 font-mono font-bold text-blue-600">${r.requirement_number} <span class="font-sans font-medium text-slate-800">• ${r.department_name}</span></div>
                  <p class="text-xs text-slate-500 mt-1">${r.title}</p>
                </div>
                <div class="flex items-center gap-2">
                  <button onclick="App.runStockCheck(${r.id})" class="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-semibold">🔍 Check Stock</button>
                  <button onclick="App.viewRequirementDetail(${r.id})" class="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-semibold">Details</button>
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async renderInventory(container, params = {}) {
    const items = await API.getInventory('', params.lowStockOnly || false);
    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            <i data-lucide="boxes" class="w-6 h-6 text-indigo-600"></i> Warehouse Inventory
          </h2>
          <p class="text-sm text-slate-500">Live store inventory. Stock reduces only upon Store Issue transactions and replenishes upon inspected goods acceptance.</p>
        </div>
        <div class="bg-white rounded-2xl border border-slate-200 card-shadow overflow-hidden">
          <table class="w-full text-left text-sm text-slate-600">
            <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
              <tr>
                <th class="px-5 py-3">Item Name</th>
                <th class="px-5 py-3">Category</th>
                <th class="px-5 py-3">Available Stock</th>
                <th class="px-5 py-3">Min Level</th>
                <th class="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              ${items.map(it => `
                <tr class="hover:bg-slate-50/80 transition">
                  <td class="px-5 py-3.5 font-bold text-slate-900">${it.name}</td>
                  <td class="px-5 py-3.5 text-xs"><span class="bg-slate-100 px-2 py-0.5 rounded text-slate-700">${it.category}</span></td>
                  <td class="px-5 py-3.5 font-bold ${it.is_low_stock ? 'text-amber-600' : 'text-emerald-600'} text-base">${it.available_quantity} ${it.unit_of_measurement}</td>
                  <td class="px-5 py-3.5 text-xs text-slate-500">${it.min_stock_level} ${it.unit_of_measurement}</td>
                  <td class="px-5 py-3.5">${it.is_low_stock ? '<span class="text-amber-600 font-bold text-xs uppercase">Low Stock</span>' : '<span class="text-emerald-600 font-bold text-xs uppercase">Sufficient</span>'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async renderDepartments(container) {
    const depts = await API.getDepartments();
    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2"><i data-lucide="building-2" class="w-6 h-6 text-blue-600"></i> Department Budgets</h2>
          <p class="text-sm text-slate-500">Department allocations and committed procurement expenditures.</p>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
          ${depts.map(d => `
            <div class="bg-white p-6 rounded-2xl border border-slate-200 card-shadow space-y-3">
              <span class="text-xs font-mono font-bold bg-blue-50 text-blue-700 px-2 py-0.5 rounded">${d.code}</span>
              <h3 class="font-bold text-slate-900 text-base">${d.name}</h3>
              <div class="text-xs text-slate-500 font-medium">Budget: <strong>$${(d.budget || 0).toLocaleString()}</strong></div>
              <div class="text-xs text-slate-500 font-medium">Committed Spend: <strong>$${(d.total_spending || 0).toLocaleString()}</strong></div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async renderVendors(container) {
    const vendors = await API.getVendors();
    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2"><i data-lucide="users" class="w-6 h-6 text-purple-600"></i> Vendor Directory</h2>
          <p class="text-sm text-slate-500">Qualified suppliers, products/services, standard pricing, and verified ratings.</p>
        </div>
        <div class="bg-white rounded-2xl border border-slate-200 card-shadow overflow-hidden">
          <table class="w-full text-left text-sm text-slate-600">
            <thead class="bg-slate-50 text-xs uppercase text-slate-400 font-semibold border-b border-slate-100">
              <tr>
                <th class="px-5 py-3">Vendor / Company</th>
                <th class="px-5 py-3">Contact</th>
                <th class="px-5 py-3">Products / Services</th>
                <th class="px-5 py-3">Rating</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              ${vendors.map(v => `
                <tr class="hover:bg-slate-50/80 transition">
                  <td class="px-5 py-3.5"><div class="font-bold text-slate-900">${v.vendor_name}</div><div class="text-xs text-slate-400">${v.company_name}</div></td>
                  <td class="px-5 py-3.5 text-xs">${v.contact_person} • ${v.email}</td>
                  <td class="px-5 py-3.5 text-xs text-slate-700">${v.products_supplied}</td>
                  <td class="px-5 py-3.5 font-bold text-amber-600">★ ${v.vendor_rating}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  async renderAuditLogs(container) {
    const logs = await API.getAuditLogs();
    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h2 class="text-2xl font-bold text-slate-900 tracking-tight flex items-center gap-2"><i data-lucide="history" class="w-6 h-6 text-slate-700"></i> Audit Ledger</h2>
          <p class="text-sm text-slate-500">Immutable audit log of all transactions, approvals, stock deductions, and settlements.</p>
        </div>
        <div class="bg-white rounded-2xl border border-slate-200 card-shadow overflow-hidden">
          <table class="w-full text-left text-xs text-slate-600 font-mono">
            <thead class="bg-slate-50 text-slate-400 font-sans font-semibold border-b border-slate-100">
              <tr>
                <th class="px-5 py-3">Timestamp</th>
                <th class="px-5 py-3">User & Role</th>
                <th class="px-5 py-3">Action</th>
                <th class="px-5 py-3">Entity</th>
                <th class="px-5 py-3">Details</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              ${logs.map(l => `
                <tr>
                  <td class="px-5 py-2.5 text-slate-400">${l.timestamp.substring(0, 19).replace('T', ' ')}</td>
                  <td class="px-5 py-2.5 font-sans font-semibold text-slate-800">${l.user_name} (${l.user_role})</td>
                  <td class="px-5 py-2.5 font-bold text-blue-700">${l.action}</td>
                  <td class="px-5 py-2.5 font-sans">${l.entity_type} #${l.entity_id}</td>
                  <td class="px-5 py-2.5 text-slate-500 max-w-md truncate" title='${l.details}'>${l.details}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
    lucide.createIcons();
  },

  // Helpers
  getStatusBadge(st) {
    if (!st) return '';
    let cl = 'bg-slate-100 text-slate-700 border-slate-200';
    if (st.includes('Fulfilled') || st.includes('Completed') || st.includes('Accepted')) cl = 'bg-emerald-100 text-emerald-800 border-emerald-200';
    else if (st.includes('Stock Checked') || st.includes('Pending') || st.includes('In Fulfillment')) cl = 'bg-amber-100 text-amber-800 border-amber-200';
    else if (st.includes('PR') || st.includes('PO Issued') || st.includes('Vendor Selected')) cl = 'bg-purple-100 text-purple-800 border-purple-200';
    else if (st.includes('Approved')) cl = 'bg-blue-100 text-blue-800 border-blue-200';
    else if (st.includes('Rejected')) cl = 'bg-red-100 text-red-800 border-red-200';
    return `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${cl}">${st}</span>`;
  },

  getPOStatusBadge(st) {
    return `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-slate-100 text-slate-800 border border-slate-200">${st}</span>`;
  },

  getPriorityBadge(p) {
    let cl = 'bg-blue-50 text-blue-700';
    if (p === 'Urgent') cl = 'bg-red-100 text-red-700 font-bold';
    else if (p === 'High') cl = 'bg-orange-100 text-orange-700 font-bold';
    return `<span class="px-2 py-0.5 rounded text-[10px] uppercase font-semibold ${cl}">${p}</span>`;
  },

  async loadNotifications() {
    if (!this.currentUser) return;
    try {
      const notifs = await API.getNotifications();
      const unread = notifs.filter(n => !n.is_read).length;
      const b = document.getElementById('notif-badge');
      if (b) {
        if (unread > 0) { b.textContent = unread; b.classList.remove('hidden'); }
        else { b.classList.add('hidden'); }
      }
    } catch (e) {}
  },

  async checkLowStock() {
    try {
      const low = await API.getLowStockAlerts();
      const b = document.getElementById('sidebar-low-stock-box');
      if (b && low.length > 0) b.classList.remove('hidden');
      else if (b) b.classList.add('hidden');
    } catch (e) {}
  },

  openModal(content) {
    const m = document.getElementById('global-modal');
    const c = document.getElementById('global-modal-content');
    if (m && c) { c.innerHTML = content; m.classList.remove('hidden'); }
  },

  closeModal() {
    const m = document.getElementById('global-modal');
    if (m) m.classList.add('hidden');
  },

  showToast(msg, type = 'info') {
    const cont = document.getElementById('toast-container');
    if (!cont) return;
    const t = document.createElement('div');
    const colors = {
      info: 'bg-slate-900 text-white',
      success: 'bg-emerald-600 text-white',
      warning: 'bg-amber-600 text-white',
      danger: 'bg-red-600 text-white'
    };
    t.className = `toast px-4 py-3 rounded-xl shadow-xl text-xs font-semibold ${colors[type] || colors.info}`;
    t.innerHTML = `<span>${msg}</span>`;
    cont.appendChild(t);
    setTimeout(() => { t.remove(); }, 4000);
  }
};

window.addEventListener('DOMContentLoaded', () => { App.init(); });
