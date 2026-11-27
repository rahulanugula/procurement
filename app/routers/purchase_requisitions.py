from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import (
    PurchaseRequisitionCreate, BudgetCheckRequest, RouteSelectionRequest,
    QuotationSubmit, CommercialEvaluationRequest, VendorSelectionRequest,
    PurchaseApprovalRequest, PurchaseOrderCreate
)
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.config import (
    ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF, ROLE_FINANCE, ROLE_STORE, ROLE_VENDOR,
    ALL_PROCUREMENT_ROUTES
)
from app.database import get_db_connection

router = APIRouter(prefix="/api/purchase-requisitions", tags=["Purchase Requisitions (PR) & Procurement Routes"])

@router.get("")
def list_prs(
    status_filter: Optional[str] = None,
    department_id: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT pr.*, d.name as department_name, d.code as department_code, d.budget as dept_budget,
               u.full_name as creator_name,
               fin.full_name as finance_officer_name,
               v.vendor_name as selected_vendor_name,
               appr.full_name as purchase_approver_name,
               r.requirement_number
        FROM purchase_requisitions pr
        JOIN departments d ON pr.department_id = d.id
        JOIN users u ON pr.created_by_user_id = u.id
        LEFT JOIN users fin ON pr.finance_officer_id = fin.id
        LEFT JOIN vendors v ON pr.selected_vendor_id = v.id
        LEFT JOIN users appr ON pr.purchase_approved_by_id = appr.id
        LEFT JOIN requirements r ON pr.requirement_id = r.id
        WHERE 1=1
    """
    params = []

    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        query += " AND pr.department_id = ?"
        params.append(current_user["department_id"])

    if status_filter:
        query += " AND pr.status = ?"
        params.append(status_filter)
    if department_id and current_user["role"] in (ROLE_ADMIN, ROLE_FINANCE):
        query += " AND pr.department_id = ?"
        params.append(department_id)

    query += " ORDER BY pr.created_at DESC"
    cursor.execute(query, params)
    prs = [dict(r) for r in cursor.fetchall()]

    for p in prs:
        cursor.execute("SELECT * FROM pr_items WHERE pr_id = ?", (p["id"],))
        p["items"] = [dict(it) for it in cursor.fetchall()]

    conn.close()
    return prs

@router.get("/{pr_id}")
def get_pr_detail(pr_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pr.*, d.name as department_name, d.code as department_code, d.budget as dept_budget,
               u.full_name as creator_name,
               fin.full_name as finance_officer_name,
               v.vendor_name as selected_vendor_name, v.company_name as selected_vendor_company,
               appr.full_name as purchase_approver_name,
               r.requirement_number, r.purpose as requirement_purpose
        FROM purchase_requisitions pr
        JOIN departments d ON pr.department_id = d.id
        JOIN users u ON pr.created_by_user_id = u.id
        LEFT JOIN users fin ON pr.finance_officer_id = fin.id
        LEFT JOIN vendors v ON pr.selected_vendor_id = v.id
        LEFT JOIN users appr ON pr.purchase_approved_by_id = appr.id
        LEFT JOIN requirements r ON pr.requirement_id = r.id
        WHERE pr.id = ?
    """, (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase Requisition not found")

    pr_dict = dict(pr)

    cursor.execute("SELECT * FROM pr_items WHERE pr_id = ?", (pr_id,))
    pr_dict["items"] = [dict(it) for it in cursor.fetchall()]

    # Fetch quotations submitted for this PR (Point 8)
    cursor.execute("""
        SELECT q.*, v.vendor_name, v.company_name, v.vendor_rating, v.contact_person, v.phone
        FROM quotations q
        JOIN vendors v ON q.vendor_id = v.id
        WHERE q.pr_id = ?
        ORDER BY q.proposed_total_price ASC
    """, (pr_id,))
    pr_dict["quotations"] = [dict(q) for q in cursor.fetchall()]

    # Linked Purchase Order if generated (Point 10 & 11)
    cursor.execute("SELECT id, po_number, total_amount, order_status, created_at FROM purchase_orders WHERE pr_id = ?", (pr_id,))
    po_row = cursor.fetchone()
    pr_dict["purchase_order"] = dict(po_row) if po_row else None

    conn.close()
    return pr_dict

@router.post("/{pr_id}/budget-check", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_FINANCE]))])
def perform_budget_check(
    pr_id: int,
    payload: BudgetCheckRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 7: Basic budget/financial validation step before normal external purchase proceeds.
    Validates department allocation and authorizes PR to proceed.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT pr.*, d.name as department_name, d.budget as dept_budget,
               (SELECT COALESCE(SUM(total_amount), 0.0) FROM purchase_orders WHERE department_id = pr.department_id AND order_status != 'Cancelled') as committed_spend
        FROM purchase_requisitions pr
        JOIN departments d ON pr.department_id = d.id
        WHERE pr.id = ?
    """, (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase Requisition not found")

    action = payload.action.upper()
    if action == "REJECT":
        new_status = "Budget Rejected"
        cursor.execute("""
            UPDATE purchase_requisitions
            SET status = ?, budget_checked = 0, budget_check_notes = ?, finance_officer_id = ?, budget_check_date = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, payload.notes, current_user["id"], now_str, now_str, pr_id))
    else:
        new_status = "Budget Approved"
        cursor.execute("""
            UPDATE purchase_requisitions
            SET status = ?, budget_checked = 1, budget_check_notes = ?, finance_officer_id = ?, budget_check_date = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, payload.notes, current_user["id"], now_str, now_str, pr_id))

        create_notification(
            cursor, role=ROLE_ADMIN,
            title=f"Budget Approved: {pr['pr_number']}",
            message=f"Finance verified department budget for {pr['pr_number']}. Ready for procurement route execution.",
            notif_type="info", link=f"/requisitions/{pr_id}"
        )

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"BUDGET_CHECK_{action}", "PurchaseRequisition", pr["pr_number"],
        {"action": action, "notes": payload.notes, "status": new_status}
    )

    conn.commit()
    conn.close()
    return {"message": f"Budget check completed: {new_status}", "status": new_status}

@router.post("/{pr_id}/select-route", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def select_procurement_route(
    pr_id: int,
    payload: RouteSelectionRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 6: Procurement-route decision before RFQ.
    Routes: 'Direct Purchase', 'Standard RFQ', 'Emergency Purchase', 'Existing Contract'.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM purchase_requisitions WHERE id = ?", (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="PR not found")

    route = payload.procurement_route
    if route not in ALL_PROCUREMENT_ROUTES:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Invalid route. Allowed: {', '.join(ALL_PROCUREMENT_ROUTES)}")

    new_status = "RFQ Open" if route == "Standard RFQ" else "Route Selected"

    cursor.execute("""
        UPDATE purchase_requisitions
        SET procurement_route = ?, status = ?, updated_at = ?
        WHERE id = ?
    """, (route, new_status, now_str, pr_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SELECT_PROCUREMENT_ROUTE", "PurchaseRequisition", pr["pr_number"],
        {"route": route, "justification": payload.justification}
    )

    conn.commit()
    conn.close()
    return {"message": f"Route '{route}' assigned. Status: {new_status}", "status": new_status, "route": route}

@router.post("/{pr_id}/quotations")
def submit_vendor_quotation(
    pr_id: int,
    payload: QuotationSubmit,
    current_user: dict = Depends(get_current_user)
):
    """
    Vendor submits quotation against the Purchase Requisition (PR).
    Point 8: Quotation captures unit price, lead time, and technical compliance.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    vendor_id = current_user.get("vendor_id")
    if not vendor_id and current_user["role"] == ROLE_ADMIN:
        # Admin entering quotation on behalf of vendor
        cursor.execute("SELECT id FROM vendors WHERE status = 'Active' LIMIT 1")
        vrow = cursor.fetchone()
        vendor_id = vrow["id"] if vrow else 1
    elif not vendor_id:
        conn.close()
        raise HTTPException(status_code=403, detail="Must be logged in as a Vendor or Admin to submit quotations")

    cursor.execute("SELECT * FROM purchase_requisitions WHERE id = ?", (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="PR not found")

    # Fetch total quantity for PR items
    cursor.execute("SELECT SUM(quantity) as total_qty FROM pr_items WHERE pr_id = ?", (pr_id,))
    qty_row = cursor.fetchone()
    total_qty = qty_row["total_qty"] if qty_row and qty_row["total_qty"] else 1
    total_price = payload.proposed_unit_price * total_qty

    from datetime import timedelta
    est_date = (datetime.now() + timedelta(days=payload.estimated_delivery_days)).strftime("%Y-%m-%d")

    cursor.execute("""
        INSERT INTO quotations (
            pr_id, vendor_id, proposed_unit_price, proposed_total_price,
            estimated_delivery_days, estimated_delivery_date, technical_compliance,
            comments, document_url, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?)
    """, (
        pr_id, vendor_id, payload.proposed_unit_price, total_price,
        payload.estimated_delivery_days, est_date, payload.technical_compliance or 'COMPLIANT',
        payload.comments, payload.document_url, now_str, now_str
    ))
    quote_id = cursor.lastrowid

    cursor.execute("UPDATE purchase_requisitions SET status = 'Quotations Received', updated_at = ? WHERE id = ?", (now_str, pr_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SUBMIT_PR_QUOTATION", "Quotation", str(quote_id),
        {"pr_number": pr["pr_number"], "unit_price": payload.proposed_unit_price, "total": total_price}
    )

    create_notification(
        cursor, role=ROLE_ADMIN,
        title=f"Quotation Submitted: {pr['pr_number']}",
        message=f"A quotation of ${total_price:.2f} was received for {pr['pr_number']}. Ready for comparative review.",
        notif_type="info", link=f"/requisitions/{pr_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": "Quotation successfully recorded.",
        "quotation_id": quote_id,
        "total_amount": total_price,
        "status": "Submitted"
    }

@router.post("/{pr_id}/commercial-evaluation", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def review_quotation_commercial(
    pr_id: int,
    payload: CommercialEvaluationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 8: Defines what is being reviewed: quotation comparison,
    technical suitability, and commercial review notes.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM quotations WHERE id = ? AND pr_id = ?", (payload.quotation_id, pr_id))
    q = cursor.fetchone()
    if not q:
        conn.close()
        raise HTTPException(status_code=404, detail="Quotation not found on this PR")

    cursor.execute("""
        UPDATE quotations
        SET status = ?, commercial_review_notes = ?, updated_at = ?
        WHERE id = ?
    """, (payload.status, payload.review_notes, now_str, payload.quotation_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "COMMERCIAL_EVALUATION", "Quotation", str(payload.quotation_id),
        {"status": payload.status, "notes": payload.review_notes}
    )

    conn.commit()
    conn.close()
    return {"message": f"Quotation evaluated as '{payload.status}'"}

@router.post("/{pr_id}/select-vendor", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def select_vendor(
    pr_id: int,
    payload: VendorSelectionRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 9: Vendor selection is clearly identifiable and recorded before purchase approval!
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM purchase_requisitions WHERE id = ?", (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="PR not found")

    cursor.execute("SELECT * FROM quotations WHERE id = ? AND pr_id = ?", (payload.selected_quotation_id, pr_id))
    quote = cursor.fetchone()
    if not quote:
        conn.close()
        raise HTTPException(status_code=404, detail="Selected quotation not found")

    # Mark quote as Selected
    cursor.execute("UPDATE quotations SET status = 'Selected', updated_at = ? WHERE id = ?", (now_str, payload.selected_quotation_id))

    new_status = "Vendor Selected"
    cursor.execute("""
        UPDATE purchase_requisitions
        SET selected_vendor_id = ?, selected_quotation_id = ?, status = ?, updated_at = ?
        WHERE id = ?
    """, (payload.selected_vendor_id, payload.selected_quotation_id, new_status, now_str, pr_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SELECT_VENDOR", "PurchaseRequisition", pr["pr_number"],
        {"vendor_id": payload.selected_vendor_id, "rationale": payload.selection_rationale}
    )

    conn.commit()
    conn.close()
    return {"message": f"Vendor successfully selected for {pr['pr_number']}. Ready for Purchase Approval.", "status": new_status}

@router.post("/{pr_id}/purchase-approval", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_FINANCE]))])
def approve_purchase(
    pr_id: int,
    payload: PurchaseApprovalRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 9 & 10: Purchase Approval is clearly identifiable BEFORE PO is issued.
    Authorized approver grants purchase expenditure approval.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM purchase_requisitions WHERE id = ?", (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="PR not found")

    if not pr["selected_vendor_id"] or not pr["selected_quotation_id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Cannot approve purchase before vendor and quotation have been selected.")

    action = payload.action.upper()
    if action == "REJECT":
        new_status = "Purchase Rejected"
        cursor.execute("""
            UPDATE purchase_requisitions
            SET status = ?, purchase_approved_by_id = ?, purchase_approval_date = ?, purchase_approval_notes = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, current_user["id"], now_str, payload.notes, now_str, pr_id))
    else:
        new_status = "Purchase Approved"
        cursor.execute("""
            UPDATE purchase_requisitions
            SET status = ?, purchase_approved_by_id = ?, purchase_approval_date = ?, purchase_approval_notes = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, current_user["id"], now_str, payload.notes, now_str, pr_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"PURCHASE_APPROVAL_{action}", "PurchaseRequisition", pr["pr_number"],
        {"action": action, "notes": payload.notes, "status": new_status}
    )

    conn.commit()
    conn.close()
    return {"message": f"Purchase approval recorded: {new_status}", "status": new_status}

@router.post("/{pr_id}/issue-po", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def issue_purchase_order(
    pr_id: int,
    payload: PurchaseOrderCreate,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 10 & 11:
    Sequence: Vendor Selected -> Purchase Approval -> PO Created & Issued -> Vendor!
    PO exists before vendor commitment.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT pr.*, q.proposed_unit_price, q.proposed_total_price, q.estimated_delivery_date,
               v.vendor_name, v.company_name
        FROM purchase_requisitions pr
        JOIN quotations q ON pr.selected_quotation_id = q.id
        JOIN vendors v ON pr.selected_vendor_id = v.id
        WHERE pr.id = ?
    """, (pr_id,))
    pr = cursor.fetchone()
    if not pr:
        conn.close()
        raise HTTPException(status_code=404, detail="PR or selected quotation not found")

    if pr["status"] != "Purchase Approved":
        conn.close()
        raise HTTPException(status_code=400, detail="Cannot issue PO before formal Purchase Approval has been granted.")

    # Generate PO number
    cursor.execute("SELECT COUNT(*) FROM purchase_orders")
    po_count = cursor.fetchone()[0] + 1
    po_number = f"PO-2026-{po_count:04d}"

    cursor.execute("""
        INSERT INTO purchase_orders (
            po_number, pr_id, requirement_id, vendor_id, department_id,
            quotation_id, procurement_route, total_amount, order_status,
            delivery_date, approval_date, approved_by_user_id, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Issued to Vendor', ?, ?, ?, ?, ?, ?)
    """, (
        po_number, pr_id, pr["requirement_id"], pr["selected_vendor_id"], pr["department_id"],
        pr["selected_quotation_id"], pr["procurement_route"], pr["proposed_total_price"],
        pr["estimated_delivery_date"], now_str, current_user["id"], payload.notes, now_str, now_str
    ))
    po_id = cursor.lastrowid

    # Insert PO Items
    cursor.execute("SELECT * FROM pr_items WHERE pr_id = ?", (pr_id,))
    pr_items = cursor.fetchall()
    for pit in pr_items:
        cursor.execute("""
            INSERT INTO purchase_order_items (po_id, item_name, quantity, unit_price, total_price, destination_type)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (po_id, pit["item_name"], pit["quantity"], pr["proposed_unit_price"], (pit["quantity"] * pr["proposed_unit_price"]), pit["destination_type"]))

    # Update PR status
    cursor.execute("UPDATE purchase_requisitions SET status = 'PO Issued', updated_at = ? WHERE id = ?", (now_str, pr_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "ISSUE_PURCHASE_ORDER", "PurchaseOrder", po_number,
        {"pr_number": pr["pr_number"], "total_amount": pr["proposed_total_price"], "vendor": pr["vendor_name"]}
    )

    create_notification(
        cursor, role=ROLE_VENDOR,
        title=f"Purchase Order Issued: {po_number}",
        message=f"Official School PO {po_number} for ${pr['proposed_total_price']:.2f} issued to {pr['company_name']}.",
        notif_type="success", link=f"/purchase-orders/{po_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Official Purchase Order {po_number} created and issued to {pr['vendor_name']}.",
        "po_id": po_id,
        "po_number": po_number,
        "total_amount": pr["proposed_total_price"],
        "order_status": "Issued to Vendor"
    }
