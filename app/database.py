import sqlite3
import json
from datetime import datetime
from app.config import DB_PATH

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Roles table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS roles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT
    );
    """)

    # 2. Departments table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS departments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        code TEXT UNIQUE NOT NULL,
        head_user_id INTEGER,
        budget REAL DEFAULT 0.0,
        description TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # 3. Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        hashed_password TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL,
        department_id INTEGER,
        vendor_id INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY (department_id) REFERENCES departments (id) ON DELETE SET NULL
    );
    """)

    # 4. Items table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        category TEXT NOT NULL,
        item_type TEXT NOT NULL DEFAULT 'STOCKABLE', -- 'STOCKABLE', 'NON_STOCKABLE', 'SERVICE'
        description TEXT,
        unit_of_measurement TEXT NOT NULL DEFAULT 'Units',
        min_stock_level INTEGER NOT NULL DEFAULT 5,
        created_at TEXT NOT NULL
    );
    """)

    # 5. Inventory table (stock per item)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER UNIQUE NOT NULL,
        available_quantity INTEGER NOT NULL DEFAULT 0,
        reserved_quantity INTEGER NOT NULL DEFAULT 0,
        location TEXT DEFAULT 'Main Store',
        last_updated TEXT NOT NULL,
        FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE CASCADE
    );
    """)

    # 6. Vendors table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vendors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vendor_name TEXT NOT NULL,
        company_name TEXT NOT NULL,
        contact_person TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT,
        address TEXT,
        products_supplied TEXT,
        product_category TEXT,
        quoted_price REAL DEFAULT 0.0,
        delivery_time TEXT,
        vendor_rating REAL DEFAULT 4.5,
        status TEXT NOT NULL DEFAULT 'Active',
        created_at TEXT NOT NULL
    );
    """)

    # 7. VendorProducts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vendor_products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vendor_id INTEGER NOT NULL,
        item_id INTEGER NOT NULL,
        standard_price REAL DEFAULT 0.0,
        lead_time_days INTEGER DEFAULT 3,
        notes TEXT,
        FOREIGN KEY (vendor_id) REFERENCES vendors (id) ON DELETE CASCADE,
        FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE CASCADE,
        UNIQUE(vendor_id, item_id)
    );
    """)

    # 8. Requirements table (Point 1: Start with Requirement, not directly with Procurement)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS requirements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        requirement_number TEXT UNIQUE NOT NULL,
        department_id INTEGER NOT NULL,
        requested_by_user_id INTEGER NOT NULL,
        requirement_type TEXT NOT NULL DEFAULT 'Goods', -- 'Goods' or 'Service'
        title TEXT NOT NULL,
        purpose TEXT NOT NULL,
        priority TEXT NOT NULL DEFAULT 'Medium', -- 'Low', 'Medium', 'High', 'Urgent'
        required_date TEXT,
        status TEXT NOT NULL DEFAULT 'Submitted',
        -- Status flow: 'Draft', 'Submitted', 'Dept Approved', 'Stock Checked',
        --              'Store Issued', 'Partially Fulfilled', 'Procurement Required', 'PR Generated', 'Completed', 'Cancelled'
        approved_by_head_id INTEGER,
        dept_approval_notes TEXT,
        dept_approval_date TEXT,
        stock_checked_by_id INTEGER,
        stock_check_date TEXT,
        stock_check_notes TEXT,
        ai_analysis_json TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (department_id) REFERENCES departments (id),
        FOREIGN KEY (requested_by_user_id) REFERENCES users (id),
        FOREIGN KEY (approved_by_head_id) REFERENCES users (id),
        FOREIGN KEY (stock_checked_by_id) REFERENCES users (id)
    );
    """)

    # 9. Requirement Items table (Point 2 & 4: Stock check, store issue qty vs procure shortage)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS requirement_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        requirement_id INTEGER NOT NULL,
        item_id INTEGER,
        item_name TEXT NOT NULL,
        category TEXT,
        item_type TEXT NOT NULL DEFAULT 'STOCKABLE', -- 'STOCKABLE', 'NON_STOCKABLE', 'SERVICE'
        requested_quantity INTEGER NOT NULL,
        unit_of_measurement TEXT NOT NULL DEFAULT 'Units',
        estimated_unit_cost REAL DEFAULT 0.0,
        available_stock_at_check INTEGER DEFAULT 0,
        store_issue_quantity INTEGER DEFAULT 0,  -- Qty to issue from warehouse stock
        procure_quantity INTEGER DEFAULT 0,      -- Shortage to procure externally
        destination_type TEXT DEFAULT 'Store Stock', -- 'Store Stock', 'Direct to Department', 'Asset Register', 'Service Completed'
        fulfillment_status TEXT DEFAULT 'Pending', -- 'Pending', 'Stock Available', 'Store Issued', 'Procurement Needed', 'Fulfilled'
        description TEXT,
        FOREIGN KEY (requirement_id) REFERENCES requirements (id) ON DELETE CASCADE,
        FOREIGN KEY (item_id) REFERENCES items (id)
    );
    """)

    # 10. Store Issues table (Point 3: Stock reduces ONLY when an actual Store Issue transaction is performed)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS store_issues (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        issue_number TEXT UNIQUE NOT NULL,
        requirement_id INTEGER NOT NULL,
        department_id INTEGER NOT NULL,
        issued_by_user_id INTEGER NOT NULL,
        recipient_name TEXT NOT NULL,
        issue_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Issued', -- 'Issued', 'Cancelled'
        notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (requirement_id) REFERENCES requirements (id),
        FOREIGN KEY (department_id) REFERENCES departments (id),
        FOREIGN KEY (issued_by_user_id) REFERENCES users (id)
    );
    """)

    # 11. Store Issue Items table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS store_issue_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_issue_id INTEGER NOT NULL,
        requirement_item_id INTEGER,
        item_id INTEGER NOT NULL,
        item_name TEXT NOT NULL,
        quantity_issued INTEGER NOT NULL,
        unit_of_measurement TEXT NOT NULL DEFAULT 'Units',
        FOREIGN KEY (store_issue_id) REFERENCES store_issues (id) ON DELETE CASCADE,
        FOREIGN KEY (item_id) REFERENCES items (id)
    );
    """)

    # 12. Purchase Requisitions (PR) table (Point 5, 6, 7: PR created when purchase required, route selection, budget check)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_requisitions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pr_number TEXT UNIQUE NOT NULL,
        requirement_id INTEGER,
        department_id INTEGER NOT NULL,
        created_by_user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        justification TEXT NOT NULL,
        total_estimated_amount REAL DEFAULT 0.0,
        procurement_route TEXT NOT NULL DEFAULT 'Standard RFQ', -- 'Direct Purchase', 'Standard RFQ', 'Emergency Purchase', 'Existing Contract'
        budget_checked INTEGER DEFAULT 0,
        budget_check_notes TEXT,
        finance_officer_id INTEGER,
        budget_check_date TEXT,
        status TEXT NOT NULL DEFAULT 'Pending Budget Check',
        -- Status flow: 'Draft', 'Pending Budget Check', 'Budget Approved', 'RFQ Open', 'Quotations Received',
        --              'Vendor Selected', 'Purchase Approved', 'PO Created', 'Rejected', 'Completed'
        selected_vendor_id INTEGER,
        selected_quotation_id INTEGER,
        purchase_approved_by_id INTEGER,
        purchase_approval_date TEXT,
        purchase_approval_notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (requirement_id) REFERENCES requirements (id),
        FOREIGN KEY (department_id) REFERENCES departments (id),
        FOREIGN KEY (created_by_user_id) REFERENCES users (id),
        FOREIGN KEY (finance_officer_id) REFERENCES users (id),
        FOREIGN KEY (selected_vendor_id) REFERENCES vendors (id),
        FOREIGN KEY (purchase_approved_by_id) REFERENCES users (id)
    );
    """)

    # 13. PR Items table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pr_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pr_id INTEGER NOT NULL,
        requirement_item_id INTEGER,
        item_name TEXT NOT NULL,
        category TEXT,
        item_type TEXT NOT NULL DEFAULT 'STOCKABLE',
        quantity INTEGER NOT NULL,
        unit_of_measurement TEXT NOT NULL DEFAULT 'Units',
        estimated_unit_price REAL DEFAULT 0.0,
        estimated_total_price REAL DEFAULT 0.0,
        destination_type TEXT DEFAULT 'Store Stock',
        notes TEXT,
        FOREIGN KEY (pr_id) REFERENCES purchase_requisitions (id) ON DELETE CASCADE,
        FOREIGN KEY (requirement_item_id) REFERENCES requirement_items (id)
    );
    """)

    # 14. Quotations table (Point 8 & 9: quotation comparison, technical compliance, commercial review)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS quotations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pr_id INTEGER NOT NULL,
        vendor_id INTEGER NOT NULL,
        proposed_unit_price REAL NOT NULL,
        proposed_total_price REAL NOT NULL,
        estimated_delivery_days INTEGER NOT NULL,
        estimated_delivery_date TEXT,
        technical_compliance TEXT DEFAULT 'COMPLIANT', -- 'COMPLIANT', 'NON_COMPLIANT', 'DEVIATIONS_NOTED'
        commercial_review_notes TEXT,
        comments TEXT,
        document_url TEXT,
        status TEXT NOT NULL DEFAULT 'Submitted', -- 'Submitted', 'Under Review', 'Recommended', 'Selected', 'Rejected'
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (pr_id) REFERENCES purchase_requisitions (id) ON DELETE CASCADE,
        FOREIGN KEY (vendor_id) REFERENCES vendors (id)
    );
    """)

    # 15. Purchase Orders table (Point 10 & 11: Vendor selected -> Purchase Approval -> PO Issued)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_number TEXT UNIQUE NOT NULL,
        pr_id INTEGER,
        requirement_id INTEGER,
        vendor_id INTEGER NOT NULL,
        department_id INTEGER NOT NULL,
        quotation_id INTEGER,
        procurement_route TEXT NOT NULL DEFAULT 'Standard RFQ',
        total_amount REAL NOT NULL,
        order_status TEXT NOT NULL DEFAULT 'Approved',
        -- Status flow: 'Approved', 'Issued to Vendor', 'Vendor Accepted', 'In Fulfillment',
        --              'Delivered', 'Receipt & Inspection Done', 'Invoiced', 'Paid', 'Completed', 'Cancelled'
        delivery_date TEXT,
        approval_date TEXT,
        approved_by_user_id INTEGER,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (pr_id) REFERENCES purchase_requisitions (id),
        FOREIGN KEY (requirement_id) REFERENCES requirements (id),
        FOREIGN KEY (vendor_id) REFERENCES vendors (id),
        FOREIGN KEY (department_id) REFERENCES departments (id),
        FOREIGN KEY (quotation_id) REFERENCES quotations (id),
        FOREIGN KEY (approved_by_user_id) REFERENCES users (id)
    );
    """)

    # 16. Purchase Order Items table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_id INTEGER NOT NULL,
        item_name TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        total_price REAL NOT NULL,
        destination_type TEXT DEFAULT 'Store Stock',
        FOREIGN KEY (po_id) REFERENCES purchase_orders (id) ON DELETE CASCADE
    );
    """)

    # 17. Goods / Services Receipts (GRN / SRN) table (Point 12, 13, 14: Receipt != Acceptance, Inspection, Accepted/Rejected)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS goods_receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        receipt_number TEXT UNIQUE NOT NULL,
        po_id INTEGER NOT NULL,
        vendor_id INTEGER NOT NULL,
        received_by_user_id INTEGER NOT NULL,
        receipt_date TEXT NOT NULL,
        delivery_note_number TEXT,
        carrier_tracking TEXT,
        overall_status TEXT NOT NULL DEFAULT 'Pending Inspection',
        -- Status flow: 'Pending Inspection', 'Inspected - Accepted', 'Inspected - Rejected', 'Partially Accepted'
        inspection_date TEXT,
        inspected_by_user_id INTEGER,
        inspection_notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (po_id) REFERENCES purchase_orders (id),
        FOREIGN KEY (vendor_id) REFERENCES vendors (id),
        FOREIGN KEY (received_by_user_id) REFERENCES users (id),
        FOREIGN KEY (inspected_by_user_id) REFERENCES users (id)
    );
    """)

    # 18. Goods Receipt Items & Inspection table (Point 13 & 14: Destination routing: Store, Dept, Asset, Service)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS goods_receipt_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        receipt_id INTEGER NOT NULL,
        po_item_id INTEGER,
        item_name TEXT NOT NULL,
        quantity_received INTEGER NOT NULL,
        quantity_accepted INTEGER NOT NULL DEFAULT 0,
        quantity_rejected INTEGER NOT NULL DEFAULT 0,
        rejection_reason TEXT,
        destination_type TEXT NOT NULL DEFAULT 'Store Stock', -- 'Store Stock', 'Direct to Department', 'Asset Register', 'Service Completed'
        stock_updated INTEGER DEFAULT 0,
        FOREIGN KEY (receipt_id) REFERENCES goods_receipts (id) ON DELETE CASCADE,
        FOREIGN KEY (po_item_id) REFERENCES purchase_order_items (id)
    );
    """)

    # 19. Invoices table (Point 15: Vendor Invoice, 3-way match against PO and Receipt, Payment approval)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_number TEXT NOT NULL, -- Vendor's invoice number
        po_id INTEGER NOT NULL,
        vendor_id INTEGER NOT NULL,
        receipt_id INTEGER,
        invoice_date TEXT NOT NULL,
        invoice_amount REAL NOT NULL,
        three_way_match_status TEXT DEFAULT 'Verified Match', -- 'Verified Match', 'Discrepancy Detected', 'Pending Match'
        payment_status TEXT DEFAULT 'Pending Approval', -- 'Pending Approval', 'Approved for Payment', 'Paid', 'Rejected'
        approved_by_finance_id INTEGER,
        approval_notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (po_id) REFERENCES purchase_orders (id),
        FOREIGN KEY (vendor_id) REFERENCES vendors (id),
        FOREIGN KEY (receipt_id) REFERENCES goods_receipts (id),
        FOREIGN KEY (approved_by_finance_id) REFERENCES users (id)
    );
    """)

    # 20. Payments table (Point 15: Payment & Requisition closure)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        payment_reference TEXT UNIQUE NOT NULL,
        invoice_id INTEGER NOT NULL,
        po_id INTEGER NOT NULL,
        vendor_id INTEGER NOT NULL,
        payment_amount REAL NOT NULL,
        payment_method TEXT NOT NULL DEFAULT 'Electronic Bank Transfer', -- 'Electronic Bank Transfer', 'School Check', 'Direct Debit'
        payment_date TEXT NOT NULL,
        processed_by_user_id INTEGER NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (invoice_id) REFERENCES invoices (id),
        FOREIGN KEY (po_id) REFERENCES purchase_orders (id),
        FOREIGN KEY (vendor_id) REFERENCES vendors (id),
        FOREIGN KEY (processed_by_user_id) REFERENCES users (id)
    );
    """)

    # 21. Controlled Comments table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type TEXT NOT NULL DEFAULT 'Requirement', -- 'Requirement', 'PR', 'PO'
        entity_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        user_role TEXT NOT NULL,
        user_name TEXT NOT NULL,
        comment_text TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Approved', -- 'Approved', 'Pending Moderation', 'Rejected'
        admin_review_reason TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id)
    );
    """)

    # 22. Notifications table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        role TEXT,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT DEFAULT 'info',
        link TEXT,
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id)
    );
    """)

    # 23. AuditLogs table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        user_name TEXT NOT NULL,
        user_role TEXT NOT NULL,
        action TEXT NOT NULL,
        entity_type TEXT NOT NULL,
        entity_id TEXT,
        details TEXT,
        timestamp TEXT NOT NULL
    );
    """)

    # 24. Legacy Compatibility Table / View for procurement_requests
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS procurement_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_number TEXT UNIQUE NOT NULL,
        department_id INTEGER NOT NULL,
        submitted_by_user_id INTEGER NOT NULL,
        purpose TEXT NOT NULL,
        priority TEXT NOT NULL DEFAULT 'Medium',
        required_delivery_date TEXT,
        status TEXT NOT NULL DEFAULT 'Pending Admin Review',
        assigned_vendor_id INTEGER,
        ai_analysis_json TEXT,
        admin_review_notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS request_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id INTEGER NOT NULL,
        item_id INTEGER,
        item_name TEXT NOT NULL,
        category TEXT,
        requested_quantity INTEGER NOT NULL,
        approved_quantity INTEGER DEFAULT 0,
        stock_fulfilled_quantity INTEGER DEFAULT 0,
        procure_quantity INTEGER DEFAULT 0,
        unit_price_estimate REAL DEFAULT 0.0,
        description TEXT,
        status TEXT NOT NULL DEFAULT 'Pending'
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS approvals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id INTEGER NOT NULL,
        admin_user_id INTEGER NOT NULL,
        action TEXT NOT NULL,
        notes TEXT,
        decision_details TEXT,
        created_at TEXT NOT NULL
    );
    """)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database schema initialized successfully.")
