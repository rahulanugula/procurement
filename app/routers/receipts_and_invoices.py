from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import (
    GoodsReceiptCreate, InspectionReportSubmit, VendorInvoiceSubmit,
    PaymentApprovalRequest, PaymentProcessRequest
)
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.services.inventory_service import replenish_inventory_stock
from app.config import (
    ROLE_ADMIN, ROLE_STORE, ROLE_INSPECTOR, ROLE_FINANCE, ROLE_VENDOR,
    DEST_STORE, DEST_DEPT, DEST_ASSET, DEST_SERVICE
)
from app.database import get_db_connection

router = APIRouter(prefix="/api/receipts-and-invoices", tags=["Goods Receipt, Inspection, Invoicing & Payments"])

# --------------------------------------------------------------------------
# 1. GOODS & SERVICE RECEIPTS (Point 12: Receiving != Acceptance)
# --------------------------------------------------------------------------
@router.get("/receipts")
def list_receipts(po_id: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT gr.*, po.po_number, po.procurement_route, v.vendor_name,
               u.full_name as receiver_name, insp.full_name as inspector_name
        FROM goods_receipts gr
        JOIN purchase_orders po ON gr.po_id = po.id
        JOIN vendors v ON gr.vendor_id = v.id
        JOIN users u ON gr.received_by_user_id = u.id
        LEFT JOIN users insp ON gr.inspected_by_user_id = insp.id
        WHERE 1=1
    """
    params = []
    if po_id:
        query += " AND gr.po_id = ?"
        params.append(po_id)

    query += " ORDER BY gr.created_at DESC"
    cursor.execute(query, params)
    receipts = [dict(r) for r in cursor.fetchall()]

    for r in receipts:
        cursor.execute("SELECT * FROM goods_receipt_items WHERE receipt_id = ?", (r["id"],))
        r["items"] = [dict(it) for it in cursor.fetchall()]

    conn.close()
    return receipts

@router.post("/receipts", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_STORE, ROLE_INSPECTOR]))])
def create_goods_receipt(
    payload: GoodsReceiptCreate,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 12: Receiving goods or service completion notification.
    Receiving does NOT mean acceptance! Status = 'Pending Inspection'.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM purchase_orders WHERE id = ?", (payload.po_id,))
    po = cursor.fetchone()
    if not po:
        conn.close()
        raise HTTPException(status_code=404, detail="Purchase Order not found")

    cursor.execute("SELECT COUNT(*) FROM goods_receipts")
    gr_count = cursor.fetchone()[0] + 1
    gr_number = f"GRN-2026-{gr_count:04d}"

    cursor.execute("""
        INSERT INTO goods_receipts (
            receipt_number, po_id, vendor_id, received_by_user_id,
            receipt_date, delivery_note_number, carrier_tracking,
            overall_status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending Inspection', ?)
    """, (
        gr_number, payload.po_id, po["vendor_id"], current_user["id"],
        now_str[:10], payload.delivery_note_number, payload.carrier_tracking, now_str
    ))
    receipt_id = cursor.lastrowid

    inserted_items = []
    for it in payload.items:
        cursor.execute("""
            INSERT INTO goods_receipt_items (
                receipt_id, po_item_id, item_name, quantity_received,
                quantity_accepted, quantity_rejected, destination_type, stock_updated
            ) VALUES (?, ?, ?, ?, 0, 0, 'Store Stock', 0)
        """, (receipt_id, it.po_item_id, it.item_name, it.quantity_received))
        inserted_items.append({
            "receipt_item_id": cursor.lastrowid,
            "po_item_id": it.po_item_id,
            "item_name": it.item_name,
            "quantity_received": it.quantity_received
        })

    # Update PO status to reflect goods received
    cursor.execute("UPDATE purchase_orders SET order_status = 'Delivered', updated_at = ? WHERE id = ?", (now_str, payload.po_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "RECEIVE_GOODS_GRN", "GoodsReceipt", gr_number,
        {"po_number": po["po_number"], "items_count": len(payload.items)}
    )

    create_notification(
        cursor, role=ROLE_INSPECTOR,
        title=f"Goods Received for Inspection: {gr_number}",
        message=f"Consignment received for {po['po_number']}. Pending technical inspection and acceptance.",
        notif_type="info", link=f"/receipts/{receipt_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Goods Receipt {gr_number} recorded. Pending technical inspection.",
        "receipt_id": receipt_id,
        "receipt_number": gr_number,
        "status": "Pending Inspection",
        "items": inserted_items
    }

@router.get("/receipts/{receipt_id}")
def get_receipt_detail(receipt_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT gr.*, po.po_number, po.total_amount as po_amount,
               v.vendor_name, v.company_name,
               u.full_name as receiver_name, insp.full_name as inspector_name
        FROM goods_receipts gr
        JOIN purchase_orders po ON gr.po_id = po.id
        JOIN vendors v ON gr.vendor_id = v.id
        JOIN users u ON gr.received_by_user_id = u.id
        LEFT JOIN users insp ON gr.inspected_by_user_id = insp.id
        WHERE gr.id = ?
    """, (receipt_id,))
    gr = cursor.fetchone()
    if not gr:
        conn.close()
        raise HTTPException(status_code=404, detail="Goods Receipt not found")
    res = dict(gr)
    cursor.execute("SELECT * FROM goods_receipt_items WHERE receipt_id = ?", (receipt_id,))
    res["items"] = [dict(it) for it in cursor.fetchall()]
    conn.close()
    return res

# --------------------------------------------------------------------------
# 2. TECHNICAL INSPECTION & DESTINATION ROUTING (Point 13, 14, 16)
# --------------------------------------------------------------------------
@router.post("/receipts/{receipt_id}/inspect", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_INSPECTOR, ROLE_STORE]))])
def inspect_and_accept_goods(
    receipt_id: int,
    payload: InspectionReportSubmit,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 12, 13 & 14:
    - Technical verification & condition check.
    - Items can be Accepted or Rejected with reason.
    - Rejected goods do NOT become available inventory.
    - Accepted goods are routed to their designated destination:
      * 'Store Stock' -> replenishes warehouse inventory
      * 'Direct to Department' -> handed over directly to department / custodian
      * 'Asset Register' -> recorded in capital asset register
      * 'Service Completed' -> certified completed (no stock movement)
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT gr.*, po.po_number, po.requirement_id
        FROM goods_receipts gr
        JOIN purchase_orders po ON gr.po_id = po.id
        WHERE gr.id = ?
    """, (receipt_id,))
    gr = cursor.fetchone()
    if not gr:
        conn.close()
        raise HTTPException(status_code=404, detail="Goods Receipt not found")

    has_rejections = False
    has_acceptances = False

    for insp_item in payload.items:
        cursor.execute("SELECT * FROM goods_receipt_items WHERE id = ? AND receipt_id = ?", (insp_item.receipt_item_id, receipt_id))
        grit = cursor.fetchone()
        if not grit:
            continue

        acc = insp_item.quantity_accepted
        rej = insp_item.quantity_rejected
        dest = insp_item.destination_type

        if rej > 0:
            has_rejections = True
        if acc > 0:
            has_acceptances = True

        cursor.execute("""
            UPDATE goods_receipt_items
            SET quantity_accepted = ?,
                quantity_rejected = ?,
                rejection_reason = ?,
                destination_type = ?
            WHERE id = ?
        """, (acc, rej, insp_item.rejection_reason, dest, insp_item.receipt_item_id))

        # Point 13: Replenish store stock ONLY if destination is 'Store Stock'!
        if acc > 0 and dest == DEST_STORE:
            cursor.execute("SELECT id FROM items WHERE LOWER(name) = LOWER(?)", (grit["item_name"],))
            it_row = cursor.fetchone()
            if it_row:
                replenish_inventory_stock(cursor, it_row["id"], acc, f"GRN Inspection Acceptance {gr['receipt_number']}")
                cursor.execute("UPDATE goods_receipt_items SET stock_updated = 1 WHERE id = ?", (insp_item.receipt_item_id,))
                log_audit(
                    cursor, current_user["id"], current_user["full_name"], current_user["role"],
                    "REPLENISH_STORE_STOCK", "Inventory", str(it_row["id"]),
                    {"item": grit["item_name"], "quantity_added": acc, "grn": gr["receipt_number"]}
                )

    if has_acceptances and has_rejections:
        overall = "Partially Accepted"
    elif has_acceptances:
        overall = "Inspected - Accepted"
    else:
        overall = "Inspected - Rejected"

    cursor.execute("""
        UPDATE goods_receipts
        SET overall_status = ?,
            inspection_date = ?,
            inspected_by_user_id = ?,
            inspection_notes = ?
        WHERE id = ?
    """, (overall, now_str, current_user["id"], payload.technical_certification_notes, receipt_id))

    cursor.execute("UPDATE purchase_orders SET order_status = 'Receipt & Inspection Done', updated_at = ? WHERE id = ?", (now_str, gr["po_id"]))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "TECHNICAL_INSPECTION", "GoodsReceipt", gr["receipt_number"],
        {"result": overall, "notes": payload.technical_certification_notes}
    )

    create_notification(
        cursor, role=ROLE_FINANCE,
        title=f"Inspection Complete: {gr['receipt_number']}",
        message=f"Consignment {gr['receipt_number']} has been {overall.lower()}. Ready for vendor invoice verification.",
        notif_type="success", link=f"/receipts/{receipt_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Inspection recorded: {overall}",
        "receipt_number": gr["receipt_number"],
        "overall_status": overall
    }

# --------------------------------------------------------------------------
# 3. INVOICE SUBMISSION & 3-WAY MATCHING (Point 15)
# --------------------------------------------------------------------------
@router.get("/invoices")
def list_invoices(po_id: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT inv.*, po.po_number, po.total_amount as po_amount,
               v.vendor_name, v.company_name,
               fin.full_name as finance_approver_name
        FROM invoices inv
        JOIN purchase_orders po ON inv.po_id = po.id
        JOIN vendors v ON inv.vendor_id = v.id
        LEFT JOIN users fin ON inv.approved_by_finance_id = fin.id
        WHERE 1=1
    """
    params = []
    if current_user["role"] == ROLE_VENDOR:
        query += " AND inv.vendor_id = ?"
        params.append(current_user["vendor_id"])
    if po_id:
        query += " AND inv.po_id = ?"
        params.append(po_id)

    query += " ORDER BY inv.created_at DESC"
    cursor.execute(query, params)
    invoices = [dict(i) for i in cursor.fetchall()]
    conn.close()
    return invoices

@router.post("/invoices")
def submit_vendor_invoice(
    payload: VendorInvoiceSubmit,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 15: Vendor submits invoice referencing PO.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM purchase_orders WHERE id = ?", (payload.po_id,))
    po = cursor.fetchone()
    if not po:
        conn.close()
        raise HTTPException(status_code=404, detail="PO not found")

    vendor_id = current_user.get("vendor_id") or po["vendor_id"]

    # Basic 3-way match validation (PO amount vs Invoice amount)
    diff = abs(po["total_amount"] - payload.invoice_amount)
    match_status = "Verified Match" if diff < 0.01 else "Discrepancy Detected"

    cursor.execute("""
        INSERT INTO invoices (
            invoice_number, po_id, vendor_id, receipt_id,
            invoice_date, invoice_amount, three_way_match_status,
            payment_status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending Approval', ?)
    """, (
        payload.invoice_number, payload.po_id, vendor_id, payload.receipt_id,
        payload.invoice_date or now_str[:10], payload.invoice_amount,
        match_status, now_str
    ))
    invoice_id = cursor.lastrowid

    cursor.execute("UPDATE purchase_orders SET order_status = 'Invoiced', updated_at = ? WHERE id = ?", (now_str, payload.po_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "SUBMIT_INVOICE", "Invoice", payload.invoice_number,
        {"po_number": po["po_number"], "amount": payload.invoice_amount, "match": match_status}
    )

    create_notification(
        cursor, role=ROLE_FINANCE,
        title=f"New Invoice Received: {payload.invoice_number}",
        message=f"Vendor submitted invoice for ${payload.invoice_amount:.2f} on {po['po_number']}. 3-Way Match: {match_status}.",
        notif_type="info", link=f"/invoices/{invoice_id}"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Invoice {payload.invoice_number} submitted. 3-Way Match: {match_status}.",
        "invoice_id": invoice_id,
        "three_way_match_status": match_status,
        "payment_status": "Pending Approval"
    }

# --------------------------------------------------------------------------
# 4. PAYMENT APPROVAL & SETTLEMENT / CLOSURE (Point 15)
# --------------------------------------------------------------------------
@router.post("/invoices/{invoice_id}/approve", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_FINANCE]))])
def approve_invoice_payment(
    invoice_id: int,
    payload: PaymentApprovalRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 15: Finance authorizes invoice for payment after 3-way matching verification.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,))
    inv = cursor.fetchone()
    if not inv:
        conn.close()
        raise HTTPException(status_code=404, detail="Invoice not found")

    action = payload.action.upper()
    new_status = "Approved for Payment" if action == "APPROVE" else "Rejected"

    cursor.execute("""
        UPDATE invoices
        SET payment_status = ?,
            approved_by_finance_id = ?,
            approval_notes = ?
        WHERE id = ?
    """, (new_status, current_user["id"], payload.notes, invoice_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"INVOICE_PAYMENT_{action}", "Invoice", inv["invoice_number"],
        {"status": new_status, "notes": payload.notes}
    )

    conn.commit()
    conn.close()
    return {"message": f"Invoice {inv['invoice_number']} {new_status.lower()}.", "payment_status": new_status}

@router.post("/payments", dependencies=[Depends(require_roles([ROLE_ADMIN, ROLE_FINANCE]))])
def process_payment_and_close(
    payload: PaymentProcessRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Point 15: Payment processed.
    Updates Invoice -> 'Paid'
    Updates Purchase Order -> 'Completed'
    Updates linked Requirement -> 'Completed' (Complete Requisition Closure!)
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT inv.*, po.po_number, po.requirement_id, v.vendor_name
        FROM invoices inv
        JOIN purchase_orders po ON inv.po_id = po.id
        JOIN vendors v ON inv.vendor_id = v.id
        WHERE inv.id = ?
    """, (payload.invoice_id,))
    inv = cursor.fetchone()
    if not inv:
        conn.close()
        raise HTTPException(status_code=404, detail="Invoice not found")

    cursor.execute("SELECT COUNT(*) FROM payments")
    pay_count = cursor.fetchone()[0] + 1
    pay_ref = f"PAY-2026-{pay_count:04d}"

    cursor.execute("""
        INSERT INTO payments (
            payment_reference, invoice_id, po_id, vendor_id,
            payment_amount, payment_method, payment_date,
            processed_by_user_id, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pay_ref, payload.invoice_id, inv["po_id"], inv["vendor_id"],
        inv["invoice_amount"], payload.payment_method, now_str[:10],
        current_user["id"], payload.notes, now_str
    ))
    payment_id = cursor.lastrowid

    # Mark invoice as Paid
    cursor.execute("UPDATE invoices SET payment_status = 'Paid' WHERE id = ?", (payload.invoice_id,))

    # Mark PO as Completed
    cursor.execute("UPDATE purchase_orders SET order_status = 'Completed', updated_at = ? WHERE id = ?", (now_str, inv["po_id"]))

    # Mark Requirement as Completed
    if inv["requirement_id"]:
        cursor.execute("UPDATE requirements SET status = 'Completed', updated_at = ? WHERE id = ?", (now_str, inv["requirement_id"]))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "PROCESS_PAYMENT_AND_CLOSE", "Payment", pay_ref,
        {"invoice_number": inv["invoice_number"], "amount": inv["invoice_amount"], "po_number": inv["po_number"]}
    )

    create_notification(
        cursor, role=ROLE_VENDOR,
        title=f"Payment Remitted: {pay_ref}",
        message=f"Payment of ${inv['invoice_amount']:.2f} remitted for invoice {inv['invoice_number']} via {payload.payment_method}.",
        notif_type="success"
    )

    conn.commit()
    conn.close()

    return {
        "message": f"Payment {pay_ref} executed successfully. Requisition closed.",
        "payment_id": payment_id,
        "payment_reference": pay_ref,
        "amount_paid": inv["invoice_amount"],
        "lifecycle_status": "Completed"
    }
