import json
from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import ProcurementRequestCreate, AdminApprovalRequest, ItemApprovalSpec
from app.services.jwt_auth import get_current_user, require_roles
from app.services.ai_service import parse_natural_language_request
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.inventory_service import deduct_inventory_stock
from app.config import ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF, ROLE_VENDOR
from app.database import get_db_connection

router = APIRouter(prefix="/api/requests", tags=["Procurement Requests"])

@router.get("")
def list_requests(
    status_filter: Optional[str] = None,
    department_id: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT pr.*, d.name as department_name, d.code as department_code,
               u.full_name as submitter_name, u.role as submitter_role,
               v.vendor_name as assigned_vendor_name, v.company_name as assigned_vendor_company
        FROM procurement_requests pr
        JOIN departments d ON pr.department_id = d.id
        JOIN users u ON pr.submitted_by_user_id = u.id
        LEFT JOIN vendors v ON pr.assigned_vendor_id = v.id
        WHERE 1=1
    """
    params = []

    # Role-based scoping:
    # 1. Admin: can view all
    # 2. Dept Head/Staff: view only their department
    # 3. Vendor: STRICT ISOLATION -> ONLY approved inquiries assigned to their vendor_id
    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        query += " AND pr.department_id = ?"
        params.append(current_user["department_id"])
    elif current_user["role"] == ROLE_VENDOR:
        query += " AND pr.assigned_vendor_id = ? AND pr.status IN ('Approved Inquiry Sent', 'Quotation Received', 'Purchase Order Generated', 'In Delivery', 'Completed')"
        params.append(current_user["vendor_id"])

    if status_filter:
        query += " AND pr.status = ?"
        params.append(status_filter)
    if department_id and current_user["role"] == ROLE_ADMIN:
        query += " AND pr.department_id = ?"
        params.append(department_id)

    query += " ORDER BY pr.created_at DESC"
    cursor.execute(query, params)
    requests = [dict(r) for r in cursor.fetchall()]

    for r in requests:
        cursor.execute("SELECT * FROM request_items WHERE request_id = ?", (r["id"],))
        r["items"] = [dict(it) for it in cursor.fetchall()]
        if r.get("ai_analysis_json"):
            try:
                r["ai_analysis"] = json.loads(r["ai_analysis_json"])
            except:
                r["ai_analysis"] = None
        else:
            r["ai_analysis"] = None

    conn.close()
    return requests

@router.get("/{request_id}")
def get_request_detail(request_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pr.*, d.name as department_name, d.code as department_code, d.budget as department_budget,
               u.full_name as submitter_name, u.email as submitter_email,
               v.vendor_name as assigned_vendor_name, v.company_name as assigned_vendor_company,
               v.email as assigned_vendor_email, v.vendor_rating as assigned_vendor_rating
        FROM procurement_requests pr
        JOIN departments d ON pr.department_id = d.id
        JOIN users u ON pr.submitted_by_user_id = u.id
        LEFT JOIN vendors v ON pr.assigned_vendor_id = v.id
        WHERE pr.id = ?
    """, (request_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Request not found")

    req_dict = dict(req)

    # Permission check
    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF) and current_user["department_id"] != req_dict["department_id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Unauthorized access to another department's request")
    if current_user["role"] == ROLE_VENDOR:
        if req_dict["assigned_vendor_id"] != current_user["vendor_id"] or req_dict["status"] == "Pending Admin Review":
            conn.close()
            raise HTTPException(status_code=403, detail="Unauthorized access to this procurement inquiry")

    # Fetch items
    cursor.execute("""
        SELECT ri.*, COALESCE(inv.available_quantity, 0) as current_available_stock,
               COALESCE(i.unit_of_measurement, 'Units') as unit_of_measurement
        FROM request_items ri
        LEFT JOIN items i ON ri.item_id = i.id
        LEFT JOIN inventory inv ON i.id = inv.item_id
        WHERE ri.request_id = ?
    """, (request_id,))
    req_dict["items"] = [dict(it) for it in cursor.fetchall()]

    # Fetch approvals history
    cursor.execute("""
        SELECT a.*, u.full_name as admin_name
        FROM approvals a
        JOIN users u ON a.admin_user_id = u.id
        WHERE a.request_id = ?
        ORDER BY a.created_at ASC
    """, (request_id,))
    req_dict["approvals_history"] = [dict(a) for a in cursor.fetchall()]

    # Parse AI analysis
    if req_dict.get("ai_analysis_json"):
        try:
            req_dict["ai_analysis"] = json.loads(req_dict["ai_analysis_json"])
        except:
            req_dict["ai_analysis"] = None

    conn.close()
    return req_dict

@router.post("", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF]))])
def create_request(payload: ProcurementRequestCreate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    dept_id = payload.department_id or current_user.get("department_id")
    if not dept_id:
        conn.close()
        raise HTTPException(status_code=400, detail="Department is required")

    # Auto-generate human-readable request number (e.g. REQ-2026-0001)
    cursor.execute("SELECT COUNT(*) FROM procurement_requests")
    req_count = cursor.fetchone()[0] + 1
    req_number = f"REQ-2026-{req_count:04d}"

    # Process AI Intelligence if not already provided
    ai_json_str = None
    if payload.ai_analysis:
        ai_json_str = json.dumps(payload.ai_analysis)
    elif payload.raw_ai_text:
        ai_result = parse_natural_language_request(payload.raw_ai_text, dept_id)
        ai_json_str = json.dumps(ai_result)

    # Initial status MUST BE 'Pending Admin Review'
    initial_status = "Pending Admin Review"

    cursor.execute("""
        INSERT INTO procurement_requests (
            request_number, department_id, submitted_by_user_id, purpose,
            priority, required_delivery_date, status, ai_analysis_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        req_number, dept_id, current_user["id"], payload.purpose,
        payload.priority, payload.required_delivery_date, initial_status, ai_json_str, now_str, now_str
    ))
    request_id = cursor.lastrowid

    # Insert items
    for item in payload.items:
        # Match item_id if missing
        matched_item_id = item.item_id
        if not matched_item_id:
            cursor.execute("SELECT id FROM items WHERE LOWER(name) = LOWER(?)", (item.item_name,))
            matched = cursor.fetchone()
            if matched:
                matched_item_id = matched["id"]

        cursor.execute("""
            INSERT INTO request_items (
                request_id, item_id, item_name, category, requested_quantity,
                approved_quantity, stock_fulfilled_quantity, procure_quantity,
                unit_price_estimate, description, status
            ) VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, 'Pending')
        """, (
            request_id, matched_item_id, item.item_name, item.category or "General",
            item.requested_quantity, item.requested_quantity, item.unit_price_estimate or 0.0,
            item.description
        ))

    # Audit log
    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SUBMIT_REQUEST", "ProcurementRequest", req_number,
        {"purpose": payload.purpose, "items_count": len(payload.items), "priority": payload.priority}
    )

    # Notification to Admin
    create_notification(
        cursor, role=ROLE_ADMIN,
        title=f"New Procurement Request: {req_number}",
        message=f"{current_user['full_name']} submitted a new purchase request for {len(payload.items)} item(s). Status: Pending Admin Review.",
        notif_type="warning",
        link=f"/requests/{request_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": "Purchase request submitted successfully. Awaiting Admin review.",
        "request_id": request_id,
        "request_number": req_number,
        "status": initial_status
    }

@router.post("/{request_id}/admin-approval", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def process_admin_approval(
    request_id: int,
    payload: AdminApprovalRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    CRITICAL STEP 4 & 5: Strict Admin Approval Workflow
    Admin reviews and can:
    - APPROVE: explicitly forwards inquiry to selected vendor (status: 'Approved Inquiry Sent')
               or if 100% fulfilled from stock, completes directly ('Fulfilled from Stock')
    - REJECT: terminates request (status: 'Rejected by Admin')
    - CLARIFY: requests clarification from department (status: 'Clarification Requested')
    - MODIFY: adjusts quantities or details with audit trail
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT pr.*, d.name as department_name, u.full_name as submitter_name, u.id as submitter_id
        FROM procurement_requests pr
        JOIN departments d ON pr.department_id = d.id
        JOIN users u ON pr.submitted_by_user_id = u.id
        WHERE pr.id = ?
    """, (request_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Request not found")

    action = payload.action.upper()
    notes = payload.notes or ""

    if action == "REJECT":
        new_status = "Rejected by Admin"
        cursor.execute("""
            UPDATE procurement_requests
            SET status = ?, admin_review_notes = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, notes, now_str, request_id))

        # Record approval decision
        cursor.execute("""
            INSERT INTO approvals (request_id, admin_user_id, action, notes, decision_details, created_at)
            VALUES (?, ?, 'REJECT', ?, ?, ?)
        """, (request_id, current_user["id"], notes, json.dumps({"decision": "Rejected"}), now_str))

        # Notify Department
        create_notification(
            cursor, user_id=req["submitter_id"],
            title=f"Request {req['request_number']} Rejected",
            message=f"Admin rejected your purchase request. Reason: {notes}",
            notif_type="danger", link=f"/requests/{request_id}"
        )

    elif action == "CLARIFY":
        new_status = "Clarification Requested"
        cursor.execute("""
            UPDATE procurement_requests
            SET status = ?, admin_review_notes = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, notes, now_str, request_id))

        cursor.execute("""
            INSERT INTO approvals (request_id, admin_user_id, action, notes, decision_details, created_at)
            VALUES (?, ?, 'CLARIFY', ?, ?, ?)
        """, (request_id, current_user["id"], notes, json.dumps({"decision": "Clarification Requested"}), now_str))

        create_notification(
            cursor, user_id=req["submitter_id"],
            title=f"Clarification Needed: {req['request_number']}",
            message=f"Admin requested clarification on your request: {notes}",
            notif_type="warning", link=f"/requests/{request_id}"
        )

    elif action in ("APPROVE", "MODIFY"):
        # Process Item Approvals & Stock Deductions
        total_procure_needed = 0
        total_stock_issued = 0

        if payload.item_approvals:
            for item_spec in payload.item_approvals:
                stock_fulfill = item_spec.stock_fulfilled_quantity
                procure_qty = item_spec.procure_quantity
                total_stock_issued += stock_fulfill
                total_procure_needed += procure_qty

                # Fetch item_id
                cursor.execute("SELECT item_id, item_name, requested_quantity FROM request_items WHERE id = ?", (item_spec.request_item_id,))
                ritem = cursor.fetchone()
                if ritem:
                    # Update request_item
                    cursor.execute("""
                        UPDATE request_items
                        SET stock_fulfilled_quantity = ?,
                            procure_quantity = ?,
                            approved_quantity = ?,
                            status = 'Approved'
                        WHERE id = ?
                    """, (stock_fulfill, procure_qty, stock_fulfill + procure_qty, item_spec.request_item_id))

                    # Deduct stock if stock fulfillment was approved
                    if stock_fulfill > 0 and ritem["item_id"]:
                        deduct_inventory_stock(
                            cursor, ritem["item_id"], stock_fulfill,
                            f"Approved Stock Fulfillment for {req['request_number']}"
                        )
                        log_audit(
                            cursor, current_user["id"], current_user["full_name"], current_user["role"],
                            "DEDUCT_STOCK_FULFILLMENT", "Inventory", str(ritem["item_id"]),
                            {"item": ritem["item_name"], "quantity_issued": stock_fulfill, "request": req["request_number"]}
                        )
        else:
            # Default auto-fill from request items
            cursor.execute("SELECT * FROM request_items WHERE request_id = ?", (request_id,))
            r_items = cursor.fetchall()
            for r_it in r_items:
                total_procure_needed += r_it["requested_quantity"]
                cursor.execute("""
                    UPDATE request_items
                    SET approved_quantity = requested_quantity, procure_quantity = requested_quantity, status = 'Approved'
                    WHERE id = ?
                """, (r_it["id"],))

        # Check if external procurement is required
        if total_procure_needed > 0:
            if not payload.assigned_vendor_id:
                conn.close()
                raise HTTPException(
                    status_code=400,
                    detail="Please select a qualified vendor to forward this approved purchase inquiry to."
                )

            new_status = "Approved Inquiry Sent"
            cursor.execute("""
                UPDATE procurement_requests
                SET status = ?, assigned_vendor_id = ?, admin_review_notes = ?, updated_at = ?
                WHERE id = ?
            """, (new_status, payload.assigned_vendor_id, notes, now_str, request_id))

            # Fetch vendor details
            cursor.execute("SELECT vendor_name, email FROM vendors WHERE id = ?", (payload.assigned_vendor_id,))
            vendor_row = cursor.fetchone()
            v_name = vendor_row["vendor_name"] if vendor_row else "Selected Vendor"

            # Notify Vendor
            create_notification(
                cursor, role=ROLE_VENDOR,
                title=f"New Approved Purchase Inquiry: {req['request_number']}",
                message=f"The school administration has approved and forwarded an RFQ ({req['request_number']}) for your quotation.",
                notif_type="info", link=f"/vendor/inquiries/{request_id}"
            )

            # Notify Department
            create_notification(
                cursor, user_id=req["submitter_id"],
                title=f"Request {req['request_number']} Approved",
                message=f"Admin approved your request. (Stock issued: {total_stock_issued}, Vendor inquiry forwarded to {v_name} for {total_procure_needed} unit(s)).",
                notif_type="success", link=f"/requests/{request_id}"
            )
        else:
            # 100% fulfilled from stock
            new_status = "Fulfilled from Stock"
            cursor.execute("""
                UPDATE procurement_requests
                SET status = ?, admin_review_notes = ?, updated_at = ?
                WHERE id = ?
            """, (new_status, notes, now_str, request_id))

            create_notification(
                cursor, user_id=req["submitter_id"],
                title=f"Request {req['request_number']} Fulfilled from Stock",
                message=f"All requested items have been approved and issued directly from school inventory. Ready for collection.",
                notif_type="success", link=f"/requests/{request_id}"
            )

        # Record approval entry
        cursor.execute("""
            INSERT INTO approvals (request_id, admin_user_id, action, notes, decision_details, created_at)
            VALUES (?, ?, 'APPROVE', ?, ?, ?)
        """, (
            request_id, current_user["id"], notes,
            json.dumps({
                "assigned_vendor_id": payload.assigned_vendor_id,
                "stock_issued": total_stock_issued,
                "procure_needed": total_procure_needed
            }), now_str
        ))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"ADMIN_{action}_REQUEST", "ProcurementRequest", req["request_number"],
        {"action": action, "notes": notes, "new_status": new_status}
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Request {req['request_number']} successfully processed.",
        "new_status": new_status
    }
