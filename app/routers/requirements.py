import json
from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import (
    RequirementCreate, RequirementDeptApproval, StoreIssueTransactionCreate,
    StoreIssueLineItem, PurchaseRequisitionCreate, PRItemInput
)
from app.services.jwt_auth import get_current_user, require_roles
from app.services.ai_service import parse_natural_language_request
from app.services.inventory_service import check_stock_availability, execute_store_issue_transaction
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.config import (
    ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF, ROLE_STORE, ROLE_FINANCE,
    ROLES_INTERNAL
)
from app.database import get_db_connection

router = APIRouter(prefix="/api/requirements", tags=["Department Requirements & Store Issues"])

@router.get("")
def list_requirements(
    status_filter: Optional[str] = None,
    department_id: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT r.*, d.name as department_name, d.code as department_code,
               u.full_name as requester_name, u.role as requester_role,
               head.full_name as approver_name
        FROM requirements r
        JOIN departments d ON r.department_id = d.id
        JOIN users u ON r.requested_by_user_id = u.id
        LEFT JOIN users head ON r.approved_by_head_id = head.id
        WHERE 1=1
    """
    params = []

    # Scoping by role
    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        query += " AND r.department_id = ?"
        params.append(current_user["department_id"])

    if status_filter:
        query += " AND r.status = ?"
        params.append(status_filter)
    if department_id and current_user["role"] in (ROLE_ADMIN, ROLE_STORE, ROLE_FINANCE):
        query += " AND r.department_id = ?"
        params.append(department_id)

    query += " ORDER BY r.created_at DESC"
    cursor.execute(query, params)
    rows = [dict(r) for r in cursor.fetchall()]

    for r in rows:
        cursor.execute("SELECT * FROM requirement_items WHERE requirement_id = ?", (r["id"],))
        r["items"] = [dict(it) for it in cursor.fetchall()]
        if r.get("ai_analysis_json"):
            try:
                r["ai_analysis"] = json.loads(r["ai_analysis_json"])
            except:
                r["ai_analysis"] = None

    conn.close()
    return rows

@router.get("/{req_id}")
def get_requirement(req_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT r.*, d.name as department_name, d.code as department_code, d.budget as dept_budget,
               u.full_name as requester_name, u.email as requester_email,
               head.full_name as approver_name, checker.full_name as stock_checker_name
        FROM requirements r
        JOIN departments d ON r.department_id = d.id
        JOIN users u ON r.requested_by_user_id = u.id
        LEFT JOIN users head ON r.approved_by_head_id = head.id
        LEFT JOIN users checker ON r.stock_checked_by_id = checker.id
        WHERE r.id = ?
    """, (req_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Requirement not found")

    req_dict = dict(req)

    # Permission check
    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF) and current_user["department_id"] != req_dict["department_id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Unauthorized access to another department's requirement")

    # Fetch items with current live inventory
    cursor.execute("""
        SELECT ri.*, COALESCE(inv.available_quantity, 0) as current_warehouse_stock,
               COALESCE(i.unit_of_measurement, 'Units') as unit_of_measurement
        FROM requirement_items ri
        LEFT JOIN items i ON ri.item_id = i.id
        LEFT JOIN inventory inv ON i.id = inv.item_id
        WHERE ri.requirement_id = ?
    """, (req_id,))
    req_dict["items"] = [dict(it) for it in cursor.fetchall()]

    # Fetch store issue transactions if any
    cursor.execute("""
        SELECT si.*, u.full_name as issuer_name
        FROM store_issues si
        JOIN users u ON si.issued_by_user_id = u.id
        WHERE si.requirement_id = ?
    """, (req_id,))
    store_issues = [dict(si) for si in cursor.fetchall()]
    for si in store_issues:
        cursor.execute("SELECT * FROM store_issue_items WHERE store_issue_id = ?", (si["id"],))
        si["items"] = [dict(sii) for sii in cursor.fetchall()]
    req_dict["store_issues"] = store_issues

    # Fetch linked Purchase Requisitions if any
    cursor.execute("SELECT id, pr_number, status, total_estimated_amount, procurement_route, budget_checked FROM purchase_requisitions WHERE requirement_id = ?", (req_id,))
    req_dict["linked_prs"] = [dict(pr) for pr in cursor.fetchall()]

    if req_dict.get("ai_analysis_json"):
        try:
            req_dict["ai_analysis"] = json.loads(req_dict["ai_analysis_json"])
        except:
            req_dict["ai_analysis"] = None

    conn.close()
    return req_dict

@router.post("", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF]))])
def create_requirement(payload: RequirementCreate, current_user: dict = Depends(get_current_user)):
    """
    Point 1: Staff raises a Requirement for an item or service.
    Do NOT assume purchase is required! Status starts as 'Submitted'.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    dept_id = payload.department_id or current_user.get("department_id")
    if not dept_id:
        conn.close()
        raise HTTPException(status_code=400, detail="Department is required")

    cursor.execute("SELECT COUNT(*) FROM requirements")
    count = cursor.fetchone()[0] + 1
    req_number = f"REQ-2026-{count:04d}"

    ai_json_str = None
    if payload.ai_analysis:
        ai_json_str = json.dumps(payload.ai_analysis)
    elif payload.raw_ai_text:
        ai_res = parse_natural_language_request(payload.raw_ai_text, dept_id)
        ai_json_str = json.dumps(ai_res)

    cursor.execute("""
        INSERT INTO requirements (
            requirement_number, department_id, requested_by_user_id, requirement_type,
            title, purpose, priority, required_date, status, ai_analysis_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?)
    """, (
        req_number, dept_id, current_user["id"], payload.requirement_type,
        payload.title, payload.purpose, payload.priority, payload.required_date,
        ai_json_str, now_str, now_str
    ))
    req_id = cursor.lastrowid

    # Insert items
    for item in payload.items:
        matched_id = item.item_id
        if not matched_id and item.item_name:
            cursor.execute("SELECT id, item_type FROM items WHERE LOWER(name) = LOWER(?)", (item.item_name,))
            m = cursor.fetchone()
            if m:
                matched_id = m["id"]

        cursor.execute("""
            INSERT INTO requirement_items (
                requirement_id, item_id, item_name, category, item_type,
                requested_quantity, unit_of_measurement, estimated_unit_cost,
                destination_type, fulfillment_status, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
        """, (
            req_id, matched_id, item.item_name, item.category or "General",
            item.item_type or "STOCKABLE", item.requested_quantity,
            item.unit_of_measurement or "Units", item.estimated_unit_cost or 0.0,
            item.destination_type or "Store Stock", item.description
        ))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "RAISE_REQUIREMENT", "Requirement", req_number,
        {"title": payload.title, "type": payload.requirement_type, "items_count": len(payload.items)}
    )

    create_notification(
        cursor, role=ROLE_DEPT_HEAD,
        title=f"New Requirement Raised: {req_number}",
        message=f"{current_user['full_name']} raised a requirement for '{payload.title}'. Awaiting Department Head review.",
        notif_type="info", link=f"/requirements/{req_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Requirement {req_number} successfully raised.",
        "requirement_id": req_id,
        "requirement_number": req_number,
        "status": "Submitted"
    }

@router.post("/{req_id}/dept-approval", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_DEPT_HEAD]))])
def approve_requirement_by_head(
    req_id: int,
    payload: RequirementDeptApproval,
    current_user: dict = Depends(get_current_user)
):
    """
    Department Head Endorsement / Approval.
    Point 3: Approval NEVER deducts stock!
    Endorses requirement and forwards to Store for stock check (or directly for Service PR).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM requirements WHERE id = ?", (req_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Requirement not found")

    action = payload.action.upper()
    if action == "REJECT":
        new_status = "Dept Rejected"
        cursor.execute("""
            UPDATE requirements
            SET status = ?, approved_by_head_id = ?, dept_approval_notes = ?, dept_approval_date = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, current_user["id"], payload.notes, now_str, now_str, req_id))
    else:
        new_status = "Dept Approved"
        cursor.execute("""
            UPDATE requirements
            SET status = ?, approved_by_head_id = ?, dept_approval_notes = ?, dept_approval_date = ?, updated_at = ?
            WHERE id = ?
        """, (new_status, current_user["id"], payload.notes, now_str, now_str, req_id))

        # Notify Store Manager for stock check
        create_notification(
            cursor, role=ROLE_STORE,
            title=f"Requirement Endorsed: {req['requirement_number']}",
            message=f"{req['requirement_number']} has been endorsed by Dept Head. Ready for Store stock availability check.",
            notif_type="info", link=f"/requirements/{req_id}"
        )

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"DEPT_{action}_REQUIREMENT", "Requirement", req["requirement_number"],
        {"notes": payload.notes, "status": new_status}
    )

    conn.commit()
    conn.close()
    return {"message": f"Requirement {req['requirement_number']} updated to {new_status}.", "status": new_status}

@router.post("/{req_id}/stock-check", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_STORE]))])
def perform_store_stock_check(
    req_id: int,
    notes: Optional[str] = "Store stock check performed against live warehouse inventory.",
    current_user: dict = Depends(get_current_user)
):
    """
    Point 2 & 4: Store checks stock availability for all items in the requirement.
    Possible outcomes:
    - Fully available -> store_issue_quantity = requested_qty, procure_quantity = 0 -> Issue from Store
    - Partially available -> store_issue_quantity = available, procure_quantity = shortage -> Store issue available + PR for shortage
    - Not available -> procure_quantity = requested_qty -> PR required
    - Services -> no stock check needed -> PR required
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM requirements WHERE id = ?", (req_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Requirement not found")

    cursor.execute("SELECT * FROM requirement_items WHERE requirement_id = ?", (req_id,))
    items = cursor.fetchall()

    all_fully_available = True
    any_partial = False
    procurement_needed = False

    for it in items:
        item_id = it["item_id"]
        req_qty = it["requested_quantity"]
        itype = it["item_type"]

        if itype == "SERVICE":
            # Services have no stock
            cursor.execute("""
                UPDATE requirement_items
                SET available_stock_at_check = 0, store_issue_quantity = 0, procure_quantity = ?, fulfillment_status = 'Procurement Needed'
                WHERE id = ?
            """, (req_qty, it["id"]))
            all_fully_available = False
            procurement_needed = True
            continue

        # Stock check for goods
        stock_info = check_stock_availability(item_id, req_qty) if item_id else None
        avail = stock_info["available_quantity"] if stock_info else 0
        store_issue_qty = min(avail, req_qty)
        shortage = max(0, req_qty - store_issue_qty)

        if shortage > 0:
            all_fully_available = False
            procurement_needed = True
        if 0 < avail < req_qty:
            any_partial = True

        cursor.execute("""
            UPDATE requirement_items
            SET available_stock_at_check = ?, store_issue_quantity = ?, procure_quantity = ?,
                fulfillment_status = CASE WHEN ? = 0 THEN 'Stock Available' WHEN ? > 0 THEN 'Partially Available' ELSE 'Out of Stock' END
            WHERE id = ?
        """, (avail, store_issue_qty, shortage, shortage, store_issue_qty, it["id"]))

    if all_fully_available:
        new_status = "Stock Checked - Fully Available"
    elif any_partial:
        new_status = "Stock Checked - Partial Store Issue & PR Required"
    else:
        new_status = "Stock Checked - Procurement Required"

    cursor.execute("""
        UPDATE requirements
        SET status = ?, stock_checked_by_id = ?, stock_check_date = ?, stock_check_notes = ?, updated_at = ?
        WHERE id = ?
    """, (new_status, current_user["id"], now_str, notes, now_str, req_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "PERFORM_STOCK_CHECK", "Requirement", req["requirement_number"],
        {"result_status": new_status, "notes": notes}
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Stock check completed. Status: {new_status}",
        "status": new_status,
        "all_fully_available": all_fully_available,
        "procurement_needed": procurement_needed
    }

@router.post("/{req_id}/execute-store-issue", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_STORE]))])
def execute_store_issue(
    req_id: int,
    payload: StoreIssueTransactionCreate,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 3: Stock reduces ONLY when an actual Store Issue transaction is performed!
    Storekeeper executes the issue voucher, physically releasing goods from warehouse to recipient.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM requirements WHERE id = ?", (req_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Requirement not found")

    issue_items = [it.model_dump() for it in payload.items]
    res = execute_store_issue_transaction(
        conn, req_id, req["department_id"], current_user["id"],
        payload.recipient_name, issue_items, payload.notes or ""
    )

    # Check if there is remaining procurement shortage on requirement items
    cursor.execute("SELECT SUM(procure_quantity) as total_shortage FROM requirement_items WHERE requirement_id = ?", (req_id,))
    shortage_row = cursor.fetchone()
    shortage = shortage_row["total_shortage"] if shortage_row and shortage_row["total_shortage"] else 0

    new_status = "Partially Fulfilled from Store" if shortage > 0 else "Fulfilled from Store"
    now_str = datetime.now().isoformat()
    cursor.execute("UPDATE requirements SET status = ?, updated_at = ? WHERE id = ?", (new_status, now_str, req_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "EXECUTE_STORE_ISSUE", "StoreIssue", res["issue_number"],
        {"requirement_number": req["requirement_number"], "recipient": payload.recipient_name, "items": res["items_issued"]}
    )

    # Notify requester
    create_notification(
        cursor, user_id=req["requested_by_user_id"],
        title=f"Store Issue Executed: {res['issue_number']}",
        message=f"Store issued {len(res['items_issued'])} item line(s) to {payload.recipient_name} for {req['requirement_number']}.",
        notif_type="success", link=f"/requirements/{req_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Store Issue {res['issue_number']} successfully processed. Inventory stock deducted.",
        "issue_number": res["issue_number"],
        "status": new_status,
        "remaining_shortage": shortage
    }

@router.post("/{req_id}/create-pr-for-shortage", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_STORE, ROLE_DEPT_STAFF]))])
def create_pr_for_shortage(
    req_id: int,
    procurement_route: str = "Standard RFQ",
    justification: Optional[str] = "External procurement required to satisfy shortage balance on requirement.",
    current_user: dict = Depends(get_current_user)
):
    """
    Point 4 & 5: Once external purchase is confirmed, a Purchase Requisition (PR)
    is created for ONLY the remaining shortage (e.g. 8 footballs out of 20, or 1 HDMI cable out of 5)!
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM requirements WHERE id = ?", (req_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Requirement not found")

    cursor.execute("""
        SELECT * FROM requirement_items
        WHERE requirement_id = ? AND procure_quantity > 0
    """, (req_id,))
    shortage_items = cursor.fetchall()

    if not shortage_items:
        conn.close()
        raise HTTPException(status_code=400, detail="No shortage or external procurement needed for this requirement.")

    # Generate PR number (e.g. PR-2026-0001)
    cursor.execute("SELECT COUNT(*) FROM purchase_requisitions")
    pr_count = cursor.fetchone()[0] + 1
    pr_number = f"PR-2026-{pr_count:04d}"

    total_est = sum(it["procure_quantity"] * (it["estimated_unit_cost"] or 15.0) for it in shortage_items)

    cursor.execute("""
        INSERT INTO purchase_requisitions (
            pr_number, requirement_id, department_id, created_by_user_id,
            title, justification, total_estimated_amount, procurement_route,
            budget_checked, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Pending Budget Check', ?, ?)
    """, (
        pr_number, req_id, req["department_id"], current_user["id"],
        f"PR for {req['requirement_number']} - {req['title']}",
        justification, total_est, procurement_route, now_str, now_str
    ))
    pr_id = cursor.lastrowid

    # Insert PR Items
    for sit in shortage_items:
        cursor.execute("""
            INSERT INTO pr_items (
                pr_id, requirement_item_id, item_name, category, item_type,
                quantity, unit_of_measurement, estimated_unit_price, estimated_total_price, destination_type
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            pr_id, sit["id"], sit["item_name"], sit["category"], sit["item_type"],
            sit["procure_quantity"], sit["unit_of_measurement"],
            sit["estimated_unit_cost"] or 15.0,
            (sit["procure_quantity"] * (sit["estimated_unit_cost"] or 15.0)),
            sit["destination_type"] or "Store Stock"
        ))

    # Update requirement status to 'PR Generated'
    cursor.execute("UPDATE requirements SET status = 'PR Generated', updated_at = ? WHERE id = ?", (now_str, req_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "GENERATE_PR", "PurchaseRequisition", pr_number,
        {"requirement_number": req["requirement_number"], "route": procurement_route, "shortage_items": len(shortage_items)}
    )

    # Notify Finance for Budget Check (Point 7)
    create_notification(
        cursor, role=ROLE_FINANCE,
        title=f"New PR Created: {pr_number}",
        message=f"{pr_number} generated for requirement shortage. Awaiting Finance budget check.",
        notif_type="info", link=f"/requisitions/{pr_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Purchase Requisition {pr_number} created for shortage.",
        "pr_id": pr_id,
        "pr_number": pr_number,
        "total_estimated_amount": total_est,
        "status": "Pending Budget Check"
    }
