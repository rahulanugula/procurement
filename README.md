# AI-Powered School Procurement Management Platform

A role-based, end-to-end School Procurement and Inventory Management Platform featuring AI Procurement Request Intelligence, multi-role separation of duties, and strict governance across the entire requisition-to-settlement lifecycle.

---

## 🏛️ Core Business Principle & Governance

> **The Governing Principle**:  
> **A Department Requirement does not automatically mean a Purchase.**  
> The system must first determine *how* that requirement should be fulfilled before any external procurement is initiated.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 18-POINT REVISED PROCUREMENT LIFECYCLE                                 │
└────────────────────────────────────────────────────────────────────────────────────────────────────────┘

  [1. Department Requirement]  (Goods or Services raised by Department Staff)
              │
              ▼
  [2. Department Head Endorsement]  (Internal departmental review & approval)
              │
              ▼
  [3. Store Stock Availability Check]
         ├── Fully Available ──────▶  [4A. Full Store Issue Voucher] ──────────▶ [Requirement Fulfilled]
         │                                (Stock decremented ONLY here)
         │
         ├── Partially Available ──▶  [4B. Partial Store Issue] (12 units)
         │                                      │
         │                                      ▼
         │                            [4C. Shortage PR] (8 units) ───────────┐
         │                                                                   │
         └── Not Available ──────────────────────────────────────────────────┴─▶ [5. Purchase Requisition (PR)]
                                                                                       │
  ┌────────────────────────────────────────────────────────────────────────────────────┘
  ▼
  [6. Finance Budget Check] (Validation against Department Budget allocation)
  │
  ▼
  [7. Procurement Route Decision]
         ├── Direct / Low-Value Purchase
         ├── Standard RFQ / Competitive Bidding
         ├── Emergency Purchase
         └── Existing Vendor Contract
  │
  ▼
  [8. Quotation Intake & Commercial / Technical Review] (Compare quotes, lead times & specs)
  │
  ▼
  [9. Vendor Selection & Recommendation] (Identifiable winning supplier selected)
  │
  ▼
  [10. Purchase Approval] (Expenditure authorization by Procurement Head / Admin)
  │
  ▼
  [11. Purchase Order (PO) Issued] (Confirmed legal commitment sent to Vendor)
  │
  ▼
  [12. Delivery & Goods Receipt Note (GRN / SRN)] (Consignment logged as 'Pending Inspection')
  │       * Receiving goods does NOT mean goods acceptance!
  │
  ▼
  [13. Technical Inspection & Verification] (Spec & quality certification)
         ├── Rejected ─────────────▶ [Goods Rejected Notice] (NEVER enters inventory stock!)
         │
         └── Accepted ─────────────▶ [14. Destination Routing]
                                          ├── 'Store Stock' ─────────▶ Replenishes Warehouse Inventory
                                          ├── 'Direct to Dept' ──────▶ Handed to Custodian / Dept
                                          ├── 'Asset Register' ──────▶ Capital Asset Tagging
                                          └── 'Service Completed' ───▶ Certified (ZERO stock movement)
  │
  ▼
  [15. Vendor Invoice Submission]
  │
  ▼
  [16. 3-Way Match Verification] (Automated check: PO Price == Invoice Price && GRN Qty == Invoice Qty)
  │
  ▼
  [17. Finance Payment Approval] (Chief Financial Officer authorizes disbursement)
  │
  ▼
  [18. Payment Remitted & Complete Requisition Closure] (Voucher logged, PR & Requirement marked Closed)
```

---

## 👥 Distinct Roles & Demo Credentials (Point 17)

The system conceptually and functionally isolates duties across 7 distinct roles:

| Role | Username | Password | Full Name & Title | Responsibility & Scope |
| :--- | :--- | :--- | :--- | :--- |
| **Procurement Head / Admin** | `admin` | `admin123` | Sarah Jenkins (Principal & Chief Admin) | Requisition oversight, procurement routes, purchase approvals, master settings |
| **Department Approver** | `sports.head` | `head123` | Coach Michael Scott (Athletic Director) | Endorses department requirements before store or external actions |
| **Department Requester** | `sports.coach` | `coach123` | Marcus Flint (PE Coach / Requester) | Raises requirements for items/services needed by teaching staff |
| **Store & Warehouse Manager** | `store.manager` | `store123` | Sam Nelson (Store & Warehouse Officer) | Checks stock, executes Store Issue vouchers, logs Goods Receipt Notes (GRN) |
| **Finance Officer** | `finance.officer` | `finance123` | Fiona Gallagher (Chief Financial Officer) | Validates department budgets, performs 3-way match, approves payments |
| **Technical Inspector** | `tech.inspector` | `inspect123` | Marcus Reed (Systems & Technical Inspector)| Inspects delivered goods/services, accepts or rejects, routes to destinations |
| **Vendor** | `vendor.i` | `vendor123` | Ian Wright (Champion Sports Gear) | Reviews inquiry RFQs, submits quotations, delivers goods, submits invoices |
| **Service Vendor** | `vendor.s1` | `vendor123` | Kevin Vance (CoolAir HVAC Services) | Provides HVAC maintenance and calibration services |

> **Interactive Role-Switcher**: The top navigation bar in the web UI includes quick-switching pills for each role, allowing instant testing without manual logouts.

---

## 📌 Implementation of the 18 Revision Points

1. **Start with a Requirement, not directly with Procurement**: Department staff raise a *Requirement* (`REQ-...`). At this stage, no purchase is assumed.
2. **Stock Check Outcome Engine**: For stockable goods, the Store checks real-time availability with 3 clear outcomes:
   - *Fully available* $\rightarrow$ Full Store Issue voucher issued; requirement fulfilled immediately.
   - *Partially available* $\rightarrow$ Store Issue voucher for available stock + Purchase Requisition generated *only* for the remaining shortage.
   - *Not available* $\rightarrow$ Full Purchase Requisition generated.
3. **Approval Never Directly Deducts Stock**: Approval is merely an authorization. Stock levels in the warehouse decrement **only** when a formal `Store Issue Voucher` (`ISS-...`) is posted by the Store Manager.
4. **Partial Fulfilment Support**: Example: Requirement = 20 Footballs, Store stock = 12. The system executes a Store Issue for 12, reducing warehouse stock from 12 to 0, and creates a Purchase Requisition for the remaining **8 footballs only**.
5. **Separate Requirement, PR, and PO**:
   - `Requirement`: What is needed by the school department.
   - `Purchase Requisition (PR)`: Internal request to procure the shortage externally.
   - `Purchase Order (PO)`: Confirmed legal order issued to the winning vendor.
6. **Procurement Route Decision**: Prior to RFQ, the system chooses an appropriate purchasing route:
   - *Direct / Low-Value Purchase*
   - *Standard RFQ / Competitive Purchase*
   - *Emergency Purchase*
   - *Existing Vendor / Contract Route*
7. **Budget & Financial Validation**: Finance verifies fund availability against the requesting department's allocated budget before external procurement proceeds.
8. **Commercial & Technical Quotation Evaluation**: Quotations are compared by unit price, total price, lead time, and technical specification compliance.
9. **Identifiable Vendor Selection**: The chosen supplier is recorded with selection criteria and timestamp prior to purchase approval.
10. **Distinct Purchase Approval & PO Issuance**: Traceable two-step event: Purchase Approval is authorized by the administrator, followed by PO generation and dispatch.
11. **PO Exists Before Vendor Commitment**: Normal sequence is strictly: Approved Purchase $\rightarrow$ PO Created $\rightarrow$ Dispatched to Vendor.
12. **Goods Receipt (GRN) $\neq$ Goods Acceptance**: When goods arrive at the gate, the Store logs a `Goods Receipt Note` (`GRN-...`) with status `Pending Inspection`. Receiving does *not* constitute acceptance.
13. **Technical Inspection & Quality Verification**: A qualified Technical Inspector inspects specifications and condition.
14. **Inspection Acceptance & Rejection Routing**:
   - Rejected goods: Formally rejected with documented reasons; **never** enter available inventory.
   - Accepted goods: Routed according to their specified destination:
     - `Store Stock` $\rightarrow$ Replenishes warehouse inventory (`available_quantity`).
     - `Direct to Department` $\rightarrow$ Handed directly to the requesting department/custodian.
     - `Asset Register` $\rightarrow$ Logged in school capital asset registry.
     - `Service Completed` $\rightarrow$ Service certified complete (no inventory movement).
15. **Vendor Invoicing & 3-Way Match**:
   - Vendor submits an invoice (`INV-...`) citing the PO and GRN.
   - System validates the **3-Way Match**: PO Total == Invoice Total and Received Qty == Invoiced Qty.
16. **First-Class Services Support**:
   - Requisitions support non-stockable services (e.g. Computer Lab AC Maintenance, Autoclave Calibration).
   - Lifecycle: Service Requirement $\rightarrow$ Finance Budget Check $\rightarrow$ PO $\rightarrow$ Service Completion Receipt $\rightarrow$ Technical Inspection Certification (`Service Completed`) $\rightarrow$ Invoice $\rightarrow$ Payment.
   - **Zero store stock movement** occurs throughout the entire service lifecycle.
17. **Separation of Duties (Not Admin-Centric)**:
   - Requester $\rightarrow$ Raises requirement.
   - Approver $\rightarrow$ Endorses department requirement.
   - Store Manager $\rightarrow$ Performs stock check, executes store issues, logs GRN.
   - Procurement / Admin $\rightarrow$ Selects route, approves purchase, issues PO.
   - Finance Officer $\rightarrow$ Validates budget, verifies 3-way match, approves and executes payment.
   - Technical Inspector $\rightarrow$ Conducts inspection, certifies acceptance or rejection.
   - Vendor $\rightarrow$ Submits quotations, delivers orders, submits invoices.
18. **Clear Phase 1 Focus**: Clear, clean, and fully operational without unnecessary enterprise bloat.

---

## 🗄️ Relational Database Schema (24 Tables)

The SQLite database (`procurement.db`) implements full referential integrity (`PRAGMA foreign_keys = ON`):

```sql
-- Core Access Control & Catalogs
users                     (id, username, email, hashed_password, full_name, role, department_id, vendor_id, created_at)
roles                     (id, name, description)
departments               (id, name, code, head_user_id, budget, description, created_at)
items                     (id, name, category, item_type, description, unit_of_measurement, min_stock_level, created_at)
inventory                 (id, item_id, available_quantity, reserved_quantity, location, last_updated)
vendors                   (id, vendor_name, company_name, contact_person, email, phone, address, products_supplied, product_category, quoted_price, delivery_time, vendor_rating, status, created_at)
vendor_products           (id, vendor_id, item_id, standard_price, lead_time_days, notes)

-- Stage 1: Requirements & Department Endorsement
requirements              (id, req_number, department_id, submitted_by_user_id, requirement_type, title, purpose, priority, required_date, status, ai_analysis_json, dept_head_notes, created_at, updated_at)
requirement_items         (id, requirement_id, item_id, item_name, category, requested_quantity, unit_of_measurement, estimated_unit_cost, fulfillment_status, store_issue_quantity, procure_quantity, destination_type, description)

-- Stage 2: Store Issue Transactions (Point 3 & 4)
store_issues              (id, issue_number, requirement_id, issued_by_user_id, recipient_name, issue_date, status, created_at)
store_issue_items         (id, store_issue_id, requirement_item_id, item_id, item_name, quantity_issued, unit_of_measurement)

-- Stage 3: Purchase Requisitions (PR) & Budget Checks (Point 5, 6, 7)
purchase_requisitions     (id, pr_number, requirement_id, department_id, created_by_user_id, title, justification, estimated_total, budget_checked, budget_status, budget_notes, procurement_route, route_justification, selected_vendor_id, approval_status, approved_by_user_id, approval_notes, created_at, updated_at)
pr_items                  (id, pr_id, requirement_item_id, item_id, item_name, quantity, estimated_unit_price, estimated_total_price, specification)

-- Stage 4: Quotations & Commercial Review (Point 8 & 9)
quotations                (id, pr_id, vendor_id, proposed_unit_price, proposed_total_price, lead_time_days, technical_compliance, comments, document_url, status, admin_review_reason, created_at, updated_at)

-- Stage 5: Purchase Orders (PO) (Point 10 & 11)
purchase_orders           (id, po_number, pr_id, requirement_id, vendor_id, department_id, quotation_id, total_amount, order_status, issued_date, created_at, updated_at)
purchase_order_items      (id, po_id, pr_item_id, item_name, quantity, unit_price, total_price)

-- Stage 6: Goods Receipts (GRN) & Technical Inspection (Point 12, 13, 14, 16)
goods_receipts            (id, receipt_number, po_id, vendor_id, received_by_user_id, inspected_by_user_id, receipt_date, inspection_date, delivery_note_number, carrier_tracking, overall_status, inspection_notes, created_at)
goods_receipt_items       (id, receipt_id, po_item_id, item_name, quantity_received, quantity_accepted, quantity_rejected, rejection_reason, destination_type, stock_updated)

-- Stage 7: Invoicing & Payment (Point 15)
invoices                  (id, invoice_number, po_id, receipt_id, vendor_id, invoice_amount, invoice_date, three_way_match_status, match_details, payment_status, approved_by_finance_id, approved_at, created_at)
payments                  (id, payment_number, invoice_id, po_id, amount_paid, payment_method, processed_by_user_id, payment_date, notes, created_at)

-- Governance & Auditing
comments                  (id, entity_type, entity_id, user_id, user_role, user_name, comment_text, status, admin_review_reason, created_at)
notifications             (id, user_id, role, title, message, type, link, is_read, created_at)
audit_logs                (id, user_id, user_name, user_role, action, entity_type, entity_id, details, timestamp)
```

---

## 🧪 Verification & Automated Test Suites

The test suite thoroughly validates both partial store fulfillment and service procurement scenarios:

### 1. Run the Full Workflow Demo Test
```bash
python tests/test_workflow_demo.py
```
**Test Coverage in `test_workflow_demo.py`**:
- **Scenario A: Partial Store Issue + Shortage PR (User Point 4 & 18)**:
  1. Department staff raises Requirement `REQ-2026-0005` for 20 Footballs.
  2. Department Head reviews and endorses requirement.
  3. Store Manager performs stock check: 12 available in Store, 8 shortage to procure.
  4. Store Issue Voucher `ISS-2026-0003` is executed: warehouse stock drops $12 \rightarrow 0$.
  5. PR `PR-2026-0004` is automatically generated for only the 8 shortage footballs.
  6. Finance conducts budget check: Approved.
  7. Procurement route selected: `Standard RFQ`.
  8. Vendor I submits quotation for 8 footballs ($192.00).
  9. Winning vendor selected & purchase approved.
  10. Purchase Order `PO-2026-0004` is issued.
  11. Goods Receipt Note `GRN-2026-0004` logged as `Pending Inspection`.
  12. Technical Inspector certifies 8 accepted, routed to `Store Stock`. Warehouse stock replenishes from $0 \rightarrow 8$.
  13. Vendor submits invoice `INV-CHAMP-0042`. 3-Way Match verified (`Verified Match`).
  14. Finance releases payment `PAY-2026-0002` ($192.00). Requisition is closed.
- **Scenario B: Service Procurement (User Point 16)**:
  1. IT staff raises Service Requirement `REQ-2026-0006` for Computer Lab AC Maintenance.
  2. Stock check confirms item is non-stockable; zero store stock movement.
  3. Service PO `PO-2026-0005` issued ($350.00).
  4. Technical Inspector certifies service completed (`Service Completed`).
  5. Invoice `INV-COOLAIR-901` paid ($350.00). Requisition marked closed.

### 2. Run API Unit Tests
```bash
python tests/test_api.py
```
Validates JWT authentication, inventory CRUD, low stock alerts, vendor recommendations, and role permissions.

---

## 🚀 Running the Web Application

### 1. Start the Server
```bash
python run_server.py
```
Or directly with Uvicorn:
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Open the UI
- **Application Dashboard**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive OpenAPI Docs**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Alternative ReDoc**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

---

## 🔒 Security & Audit Controls

- **Role-Based Access Control (RBAC)**: All endpoints strictly enforce role authorization via JWT claims and HTTP 403 barriers.
- **Vendor Data Isolation**: Vendors can only access inquiries, purchase orders, and invoices assigned to their vendor ID. Warehouse inventory is completely hidden.
- **Moderated Comments**: Vendor remarks and quotation updates are queued for administrative moderation before department visibility.
- **Immutable Audit Trail**: Every status change, stock deduction, inspection report, and payment release is recorded in `audit_logs` with actor details, timestamps, and metadata.
