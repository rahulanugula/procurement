from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import OrderStatusUpdate
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.inventory_service import add_inventory_stock
from app.config import ROLE_ADMIN, ROLE_VENDOR, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF
from app.database import get_db_connection

router = APIRouter(prefix="/api/purchase-orders", tags=["Purchase Orders & Tracking"])

VALID_PO_STATUSES = [
    "Draft", "Pending Approval", "Approved", "Issued to Vendor",
    "Sent to Vendor", "Vendor Accepted", "In Fulfillment",
    "Processing", "Shipped", "Delivered", "Receipt & Inspection Done",
    "Invoiced", "Paid", "Completed", "Cancelled"
]

@router.get("")
def list_purchase_orders(
    status_filter: Optional[str] = None,
    current_user: dict = Depends(get_current_user)
):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT po.*, d.name as department_name, d.code as department_code,
               v.vendor_name, v.company_name, v.contact_person, v.phone as vendor_phone,
               pr.pr_number, pr.title as pr_title,
               r.requirement_number, r.purpose as request_purpose
        FROM purchase_orders po
        JOIN departments d ON po.department_id = d.id
        JOIN vendors v ON po.vendor_id = v.id
        LEFT JOIN purchase_requisitions pr ON po.pr_id = pr.id
        LEFT JOIN requirements r ON po.requirement_id = r.id
        WHERE 1=1
    """
    params = []

    if current_user["role"] == ROLE_VENDOR:
        query += " AND po.vendor_id = ?"
        params.append(current_user["vendor_id"])
    elif current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        query += " AND po.department_id = ?"
        params.append(current_user["department_id"])

    if status_filter:
        query += " AND po.order_status = ?"
        params.append(status_filter)

    query += " ORDER BY po.created_at DESC"
    cursor.execute(query, params)
    pos = [dict(row) for row in cursor.fetchall()]

    for po in pos:
        cursor.execute("SELECT * FROM purchase_order_items WHERE po_id = ?", (po["id"],))
        po["items"] = [dict(it) for it in cursor.fetchall()]

    conn.close()
    return pos

@router.get("/{po_id}")
def get_purchase_order(po_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT po.*, d.name as department_name, d.code as department_code,
               v.vendor_name, v.company_name, v.contact_person, v.email as vendor_email,
               v.phone as vendor_phone, v.address as vendor_address,
               pr.pr_number, pr.title as pr_title,
               r.requirement_number, r.purpose as request_purpose, r.requested_by_user_id
        FROM purchase_orders po
        JOIN departments d ON po.department_id = d.id
        JOIN vendors v ON po.vendor_id = v.id
        LEFT JOIN purchase_requisitions pr ON po.pr_id = pr.id
        LEFT JOIN requirements r ON po.requirement_id = r.id
        WHERE po.id = ?
    """, (po_id,))
    po = cursor.fetchone()
    if not po:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase order not found")

    po_dict = dict(po)

    # Permission check
    if current_user["role"] == ROLE_VENDOR and po_dict["vendor_id"] != current_user["vendor_id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Unauthorized access to this purchase order")
    if current_user["role"] in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF) and po_dict["department_id"] != current_user["department_id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Unauthorized access to this purchase order")

    cursor.execute("SELECT * FROM purchase_order_items WHERE po_id = ?", (po_id,))
    po_dict["items"] = [dict(it) for it in cursor.fetchall()]

    conn.close()
    return po_dict

@router.post("/{po_id}/status")
def update_po_status(po_id: int, payload: OrderStatusUpdate, current_user: dict = Depends(get_current_user)):
    """
    Updates PO fulfillment status:
    - Vendor can update: 'Vendor Accepted', 'Processing', 'Shipped', 'Delivered'
    - Admin can update to any valid status
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT po.*, pr.pr_number, r.requirement_number, r.requested_by_user_id, v.vendor_name
        FROM purchase_orders po
        LEFT JOIN purchase_requisitions pr ON po.pr_id = pr.id
        LEFT JOIN requirements r ON po.requirement_id = r.id
        JOIN vendors v ON po.vendor_id = v.id
        WHERE po.id = ?
    """, (po_id,))
    po = cursor.fetchone()
    if not po:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase order not found")

    new_status = payload.order_status
    if new_status not in VALID_PO_STATUSES:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {', '.join(VALID_PO_STATUSES)}")

    if current_user["role"] == ROLE_VENDOR:
        if po["vendor_id"] != current_user["vendor_id"]:
            conn.close()
            raise HTTPException(status_code=403, detail="Unauthorized access to this PO")
        allowed_vendor_transitions = ["Vendor Accepted", "In Fulfillment", "Processing", "Shipped", "Delivered"]
        if new_status not in allowed_vendor_transitions:
            conn.close()
            raise HTTPException(status_code=403, detail=f"Vendor can only update status to: {', '.join(allowed_vendor_transitions)}")

    # Update PO
    notes_append = f"[{current_user['role']} - {now_str[:10]}]: {payload.notes}" if payload.notes else ""
    cursor.execute("""
        UPDATE purchase_orders
        SET order_status = ?, notes = COALESCE(notes || '\n', '') || ?, updated_at = ?
        WHERE id = ?
    """, (new_status, notes_append, now_str, po_id))

    # Sync requirement status if appropriate
    if new_status in ("Shipped", "Delivered") and po["requirement_id"]:
        cursor.execute("UPDATE requirements SET updated_at = ? WHERE id = ?", (now_str, po["requirement_id"]))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "UPDATE_PO_STATUS", "PurchaseOrder", po["po_number"],
        {"old_status": po["order_status"], "new_status": new_status, "notes": payload.notes}
    )

    # Notifications
    notify_role = ROLE_ADMIN if current_user["role"] == ROLE_VENDOR else ROLE_VENDOR
    create_notification(
        cursor, role=notify_role,
        title=f"Order Status Update: {po['po_number']}",
        message=f"Order {po['po_number']} status updated to '{new_status}' by {current_user['full_name']}.",
        notif_type="info", link=f"/purchase-orders/{po_id}"
    )

    conn.commit()
    conn.close()

    return {"message": f"PO status updated to '{new_status}' successfully", "order_status": new_status}

@router.post("/{po_id}/verify-delivery", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def verify_delivery_and_close(po_id: int, current_user: dict = Depends(get_current_user)):
    """
    CRITICAL STEP 13 & 14:
    Admin physically verifies delivery of goods, replenishes warehouse inventory,
    marks PO as 'Completed', and closes the associated procurement request as 'Completed'.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT po.*, pr.pr_number, r.requirement_number, r.requested_by_user_id, v.vendor_name
        FROM purchase_orders po
        LEFT JOIN purchase_requisitions pr ON po.pr_id = pr.id
        LEFT JOIN requirements r ON po.requirement_id = r.id
        JOIN vendors v ON po.vendor_id = v.id
        WHERE po.id = ?
    """, (po_id,))
    po = cursor.fetchone()
    if not po:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase order not found")

    # Fetch PO items to replenish inventory
    cursor.execute("SELECT * FROM purchase_order_items WHERE po_id = ?", (po_id,))
    po_items = cursor.fetchall()

    for item in po_items:
        # Match inventory item
        cursor.execute("SELECT id FROM items WHERE LOWER(name) = LOWER(?)", (item["item_name"],))
        it_row = cursor.fetchone()
        if it_row:
            add_inventory_stock(cursor, it_row["id"], item["quantity"], f"Delivery Verified for {po['po_number']}")
            log_audit(
                cursor, current_user["id"], current_user["full_name"], current_user["role"],
                "REPLENISH_STOCK_DELIVERY", "Inventory", str(it_row["id"]),
                {"item": item["item_name"], "quantity_added": item["quantity"], "po": po["po_number"]}
            )

    # Mark PO as Completed
    cursor.execute("""
        UPDATE purchase_orders
        SET order_status = 'Completed', updated_at = ?
        WHERE id = ?
    """, (now_str, po_id))

    # Mark Requirement as Completed if linked
    if po["requirement_id"]:
        cursor.execute("""
            UPDATE requirements
            SET status = 'Completed', updated_at = ?
            WHERE id = ?
        """, (now_str, po["requirement_id"]))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "VERIFY_DELIVERY_COMPLETE", "PurchaseOrder", po["po_number"],
        {"requirement_number": po["requirement_number"], "final_status": "Completed"}
    )

    # Notify Submitter and Vendor
    if po["requested_by_user_id"]:
        create_notification(
            cursor, user_id=po["requested_by_user_id"],
            title=f"Delivery Verified: {po['po_number']}",
            message=f"Admin has verified the physical delivery for requirement {po['requirement_number']}. All items inspected and accepted.",
            notif_type="success", link=f"/requirements/{po['requirement_id']}"
        )

    create_notification(
        cursor, role=ROLE_VENDOR,
        title=f"Order Completed: {po['po_number']}",
        message=f"School Admin has verified delivery for order {po['po_number']}. Payment processing will proceed.",
        notif_type="success", link=f"/vendor/purchase-orders/{po_id}"
    )

    conn.commit()
    conn.close()

    return {"message": "Delivery verified and request marked Completed. Inventory updated.", "order_status": "Completed"}
