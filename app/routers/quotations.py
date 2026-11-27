from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
import json
from app.models.schemas import QuotationSubmit, QuotationModeration, FinalPurchaseApproval
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.config import ROLE_ADMIN, ROLE_VENDOR, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF
from app.database import get_db_connection

router = APIRouter(prefix="/api/quotations", tags=["Vendor Quotations & Moderation"])

@router.post("", dependencies=[Depends(require_roles([ROLE_VENDOR]))])
def submit_quotation(payload: QuotationSubmit, current_user: dict = Depends(get_current_user)):
    """
    Step 7 & 8: Vendor submits a quotation for an approved purchase inquiry.
    CRITICAL RULE: The quotation FIRST appears in the Admin Review Queue as 'Pending Admin Moderation'.
    It is NOT visible to the department until approved by an Administrator.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    vendor_id = current_user.get("vendor_id")
    if not vendor_id:
        conn.close()
        raise HTTPException(status_code=400, detail="Current vendor account not linked to vendor profile")

    # Verify request exists and is assigned to this vendor and approved
    cursor.execute("""
        SELECT pr.*, d.name as department_name, d.id as department_id
        FROM procurement_requests pr
        JOIN departments d ON pr.department_id = d.id
        WHERE pr.id = ?
    """, (payload.request_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Inquiry not found")

    if req["assigned_vendor_id"] != vendor_id:
        conn.close()
        raise HTTPException(status_code=403, detail="Unauthorized: Inquiry not assigned to your vendor organization")

    if req["status"] not in ("Approved Inquiry Sent", "Quotation Received"):
        conn.close()
        raise HTTPException(status_code=400, detail="Inquiry is not in a status that accepts vendor quotations")

    # Fetch request items to compute total quantity
    cursor.execute("SELECT SUM(procure_quantity) as total_qty FROM request_items WHERE request_id = ?", (payload.request_id,))
    qty_row = cursor.fetchone()
    procure_qty = qty_row["total_qty"] if qty_row and qty_row["total_qty"] else 1
    total_price = payload.proposed_unit_price * procure_qty

    # Estimated delivery date computation
    from datetime import timedelta
    est_date = (datetime.now() + timedelta(days=payload.estimated_delivery_days)).strftime("%Y-%m-%d")

    initial_status = "Pending Admin Moderation"

    cursor.execute("""
        INSERT INTO quotations (
            request_id, vendor_id, proposed_unit_price, proposed_total_price,
            estimated_delivery_days, estimated_delivery_date, comments,
            document_url, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.request_id, vendor_id, payload.proposed_unit_price, total_price,
        payload.estimated_delivery_days, est_date, payload.comments,
        payload.document_url, initial_status, now_str, now_str
    ))
    quotation_id = cursor.lastrowid

    # Update request status to reflect quotation received
    cursor.execute("UPDATE procurement_requests SET status = 'Quotation Received', updated_at = ? WHERE id = ?", (now_str, payload.request_id))

    # Audit log
    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SUBMIT_QUOTATION", "Quotation", str(quotation_id),
        {"request_number": req["request_number"], "unit_price": payload.proposed_unit_price, "total": total_price}
    )

    # Notify Admin about new quotation in review queue
    create_notification(
        cursor, role=ROLE_ADMIN,
        title=f"Quotation Submitted for {req['request_number']}",
        message=f"{current_user['full_name']} submitted a quotation of ${total_price:.2f}. Placed in Admin Review Queue for moderation.",
        notif_type="info", link=f"/admin/quotations-review/{quotation_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": "Quotation submitted successfully. Awaiting Admin review and moderation.",
        "quotation_id": quotation_id,
        "status": initial_status,
        "total_amount": total_price
    }

@router.get("/request/{request_id}")
def get_quotations_for_request(request_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Admin sees all quotations and statuses
    # Vendor sees only their own quotations
    # Department Head/Staff sees ONLY quotations that have been APPROVED by Admin!
    query = """
        SELECT q.*, v.vendor_name, v.company_name, v.contact_person, v.vendor_rating, v.email as vendor_email
        FROM quotations q
        JOIN vendors v ON q.vendor_id = v.id
        WHERE q.request_id = ?
    """
    params = [request_id]

    if current_user["role"] == ROLE_VENDOR:
        query += " AND q.vendor_id = ?"
        params.append(current_user["vendor_id"])
    elif current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        query += " AND q.status IN ('Approved by Admin', 'Selected for PO')"

    query += " ORDER BY q.created_at DESC"
    cursor.execute(query, params)
    quotations = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return quotations

@router.get("/admin-review-queue", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def get_admin_quotation_review_queue(current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT q.*, pr.request_number, pr.purpose, d.name as department_name,
               v.vendor_name, v.company_name, v.vendor_rating, v.phone as vendor_phone
        FROM quotations q
        JOIN procurement_requests pr ON q.request_id = pr.id
        JOIN departments d ON pr.department_id = d.id
        JOIN vendors v ON q.vendor_id = v.id
        ORDER BY q.created_at DESC
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

@router.post("/{quotation_id}/moderate", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def moderate_quotation(
    quotation_id: int,
    payload: QuotationModeration,
    current_user: dict = Depends(get_current_user)
):
    """
    Step 8: Admin Moderation of Vendor Quotation.
    Admin reviews vendor price, delivery time, and comments.
    Admin can APPROVE (making quotation visible to department) or REJECT (with admin reason).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT q.*, pr.request_number, pr.submitted_by_user_id, v.vendor_name
        FROM quotations q
        JOIN procurement_requests pr ON q.request_id = pr.id
        JOIN vendors v ON q.vendor_id = v.id
        WHERE q.id = ?
    """, (quotation_id,))
    quotation = cursor.fetchone()
    if not quotation:
        conn.close()
        raise HTTPException(status_code=404, detail="Quotation not found")

    action = payload.action.upper()
    admin_reason = payload.admin_reason or ""

    if action == "APPROVE":
        new_status = "Approved by Admin"
        cursor.execute("""
            UPDATE quotations
            SET status = ?, admin_review_reason = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, admin_reason, now_str, quotation_id))

        # Notify department staff that a vetted quotation is available
        create_notification(
            cursor, user_id=quotation["submitted_by_user_id"],
            title=f"Quotation Approved for {quotation['request_number']}",
            message=f"Admin has approved the vendor quotation from {quotation['vendor_name']} (${quotation['proposed_total_price']:.2f}).",
            notif_type="info", link=f"/requests/{quotation['request_id']}"
        )

    elif action == "REJECT":
        new_status = "Rejected by Admin"
        cursor.execute("""
            UPDATE quotations
            SET status = ?, admin_review_reason = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, admin_reason, now_str, quotation_id))

        # Notify Vendor of rejection with admin reason
        create_notification(
            cursor, role=ROLE_VENDOR,
            title=f"Quotation Rejected for {quotation['request_number']}",
            message=f"Admin rejected quotation. Reason: {admin_reason}. You may submit a revised quotation.",
            notif_type="warning", link=f"/vendor/inquiries/{quotation['request_id']}"
        )
    else:
        conn.close()
        raise HTTPException(status_code=400, detail="Invalid action. Must be APPROVE or REJECT.")

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"MODERATE_QUOTATION_{action}", "Quotation", str(quotation_id),
        {"action": action, "reason": admin_reason, "new_status": new_status}
    )

    conn.commit()
    conn.close()
    return {"message": f"Quotation moderation completed: {new_status}"}

@router.post("/{quotation_id}/final-approval", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def final_purchase_approval_and_generate_po(
    quotation_id: int,
    payload: FinalPurchaseApproval,
    current_user: dict = Depends(get_current_user)
):
    """
    CRITICAL STEP 9 & 10: Final Purchase Approval & Purchase Order Generation
    - Admin selects vendor quotation
    - Authorizes commitment of school funds
    - Automatically generates PO (e.g. PO-2026-0001)
    - Updates Request status to 'Purchase Order Generated'
    - Dispatches PO to vendor ('Sent to Vendor')
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT q.*, pr.request_number, pr.department_id, pr.submitted_by_user_id,
               v.vendor_name, v.company_name, d.name as department_name, d.budget as dept_budget
        FROM quotations q
        JOIN procurement_requests pr ON q.request_id = pr.id
        JOIN departments d ON pr.department_id = d.id
        JOIN vendors v ON q.vendor_id = v.id
        WHERE q.id = ?
    """, (quotation_id,))
    quote = cursor.fetchone()
    if not quote:
        conn.close()
        raise HTTPException(status_code=404, detail="Quotation not found")

    # Mark quote as Selected for PO
    cursor.execute("UPDATE quotations SET status = 'Selected for PO', updated_at = ? WHERE id = ?", (now_str, quotation_id))

    # Generate PO Number
    cursor.execute("SELECT COUNT(*) FROM purchase_orders")
    po_count = cursor.fetchone()[0] + 1
    po_number = f"PO-2026-{po_count:04d}"

    order_status = "Sent to Vendor"

    cursor.execute("""
        INSERT INTO purchase_orders (
            po_number, request_id, vendor_id, department_id, quotation_id,
            total_amount, order_status, delivery_date, approval_date, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        po_number, quote["request_id"], quote["vendor_id"], quote["department_id"],
        quotation_id, quote["proposed_total_price"], order_status,
        quote["estimated_delivery_date"], now_str, payload.notes, now_str, now_str
    ))
    po_id = cursor.lastrowid

    # Add PO Items
    cursor.execute("SELECT * FROM request_items WHERE request_id = ?", (quote["request_id"],))
    req_items = cursor.fetchall()
    for ri in req_items:
        qty = ri["procure_quantity"] if ri["procure_quantity"] > 0 else ri["requested_quantity"]
        unit_price = quote["proposed_unit_price"]
        item_total = unit_price * qty
        cursor.execute("""
            INSERT INTO purchase_order_items (po_id, item_name, quantity, unit_price, total_price)
            VALUES (?, ?, ?, ?, ?)
        """, (po_id, ri["item_name"], qty, unit_price, item_total))

    # Update Request Status
    cursor.execute("""
        UPDATE procurement_requests
        SET status = 'Purchase Order Generated', updated_at = ?
        WHERE id = ?
    """, (now_str, quote["request_id"]))

    # Record Admin Final Approval
    cursor.execute("""
        INSERT INTO approvals (request_id, admin_user_id, action, notes, decision_details, created_at)
        VALUES (?, ?, 'FINAL_PURCHASE_APPROVAL', ?, ?, ?)
    """, (
        quote["request_id"], current_user["id"], payload.notes,
        json.dumps({"po_number": po_number, "total_amount": quote["proposed_total_price"], "vendor": quote["vendor_name"]}),
        now_str
    ))

    # Audit log
    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "FINAL_PURCHASE_APPROVAL", "PurchaseOrder", po_number,
        {"quotation_id": quotation_id, "amount": quote["proposed_total_price"], "vendor": quote["vendor_name"]}
    )

    # Notifications
    create_notification(
        cursor, role=ROLE_VENDOR,
        title=f"Purchase Order Issued: {po_number}",
        message=f"Official School Purchase Order {po_number} for ${quote['proposed_total_price']:.2f} has been issued to {quote['company_name']}.",
        notif_type="success", link=f"/vendor/purchase-orders/{po_id}"
    )

    create_notification(
        cursor, user_id=quote["submitted_by_user_id"],
        title=f"PO Generated: {po_number}",
        message=f"Final purchase approval granted! Purchase Order {po_number} dispatched to {quote['vendor_name']}.",
        notif_type="success", link=f"/purchase-orders/{po_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": "Final purchase approved and Purchase Order created successfully.",
        "po_id": po_id,
        "po_number": po_number,
        "total_amount": quote["proposed_total_price"],
        "order_status": order_status
    }
