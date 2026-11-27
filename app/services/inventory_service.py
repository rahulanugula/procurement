from datetime import datetime
from typing import List, Dict, Any, Optional
from app.database import get_db_connection
from app.services.audit_service import log_audit

def get_inventory_items() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT i.id, i.name, i.category, i.item_type, i.description, i.unit_of_measurement, i.min_stock_level,
               COALESCE(inv.available_quantity, 0) as available_quantity,
               COALESCE(inv.reserved_quantity, 0) as reserved_quantity,
               COALESCE(inv.location, 'Main Store') as location,
               inv.last_updated
        FROM items i
        LEFT JOIN inventory inv ON i.id = inv.item_id
        WHERE i.item_type = 'STOCKABLE'
        ORDER BY i.name ASC
    """)
    rows = [dict(row) for row in cursor.fetchall()]

    for row in rows:
        cursor.execute("""
            SELECT v.id, v.vendor_name, v.company_name, v.vendor_rating, vp.standard_price, vp.lead_time_days
            FROM vendors v
            JOIN vendor_products vp ON v.id = vp.vendor_id
            WHERE vp.item_id = ?
        """, (row["id"],))
        row["associated_vendors"] = [dict(v) for v in cursor.fetchall()]
        row["is_low_stock"] = row["available_quantity"] <= row["min_stock_level"]

    conn.close()
    return rows

def get_low_stock_alerts() -> List[Dict[str, Any]]:
    items = get_inventory_items()
    return [item for item in items if item["is_low_stock"]]

def check_stock_availability(item_id: int, requested_quantity: int) -> Dict[str, Any]:
    """
    Checks real-time store inventory for an item.
    Returns available quantity, fulfillable from stock, and remaining shortage.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT i.id, i.name, i.item_type, i.unit_of_measurement,
               COALESCE(inv.available_quantity, 0) as available_quantity
        FROM items i
        LEFT JOIN inventory inv ON i.id = inv.item_id
        WHERE i.id = ?
    """, (item_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {
            "item_id": item_id,
            "item_name": "Unknown Item",
            "is_stockable": False,
            "available_quantity": 0,
            "store_fulfill_qty": 0,
            "procure_shortage_qty": requested_quantity
        }

    available = row["available_quantity"]
    is_stockable = row["item_type"] == "STOCKABLE"

    if not is_stockable:
        return {
            "item_id": item_id,
            "item_name": row["name"],
            "is_stockable": False,
            "available_quantity": 0,
            "store_fulfill_qty": 0,
            "procure_shortage_qty": requested_quantity
        }

    store_fulfill = min(available, requested_quantity)
    shortage = max(0, requested_quantity - store_fulfill)

    return {
        "item_id": item_id,
        "item_name": row["name"],
        "is_stockable": True,
        "available_quantity": available,
        "store_fulfill_qty": store_fulfill,
        "procure_shortage_qty": shortage,
        "can_fulfill_full": available >= requested_quantity,
        "can_fulfill_partial": 0 < available < requested_quantity
    }

def execute_store_issue_transaction(
    conn_or_cursor: Any,
    requirement_id: int,
    department_id: int,
    issued_by_user_id: int,
    recipient_name: str,
    items_to_issue: List[Dict[str, Any]],
    notes: str = ""
) -> Dict[str, Any]:
    """
    Point 3: Stock reduces ONLY when an actual Store Issue transaction is performed!
    Creates store_issues and store_issue_items entries, then decrements warehouse inventory.
    """
    now_str = datetime.now().isoformat()
    if hasattr(conn_or_cursor, "cursor"):
        cursor = conn_or_cursor.cursor()
        is_conn = True
    else:
        cursor = conn_or_cursor
        is_conn = False

    # Generate issue number (e.g. ISS-2026-0001)
    cursor.execute("SELECT COUNT(*) FROM store_issues")
    issue_count = cursor.fetchone()[0] + 1
    issue_number = f"ISS-2026-{issue_count:04d}"

    cursor.execute("""
        INSERT INTO store_issues (
            issue_number, requirement_id, department_id, issued_by_user_id,
            recipient_name, issue_date, status, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'Issued', ?, ?)
    """, (issue_number, requirement_id, department_id, issued_by_user_id, recipient_name, now_str[:10], notes, now_str))
    issue_id = cursor.lastrowid

    issued_summary = []
    for item in items_to_issue:
        req_item_id = item.get("requirement_item_id")
        item_id = item["item_id"]
        item_name = item["item_name"]
        qty = item["quantity_issued"]
        unit = item.get("unit_of_measurement", "Units")

        if qty <= 0:
            continue

        # Insert issue line item
        cursor.execute("""
            INSERT INTO store_issue_items (store_issue_id, requirement_item_id, item_id, item_name, quantity_issued, unit_of_measurement)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (issue_id, req_item_id, item_id, item_name, qty, unit))

        # DEDUCT STOCK ONLY HERE!
        cursor.execute("""
            UPDATE inventory
            SET available_quantity = MAX(0, available_quantity - ?),
                last_updated = ?
            WHERE item_id = ?
        """, (qty, now_str, item_id))

        # Update requirement_items store_issue_quantity & fulfillment_status
        if req_item_id:
            cursor.execute("""
                UPDATE requirement_items
                SET store_issue_quantity = store_issue_quantity + ?,
                    fulfillment_status = CASE WHEN procure_quantity > 0 THEN 'Partially Issued' ELSE 'Fulfilled from Store' END
                WHERE id = ?
            """, (qty, req_item_id))

        issued_summary.append(f"{qty} {unit} of {item_name}")

    if is_conn:
        conn_or_cursor.commit()

    return {
        "issue_id": issue_id,
        "issue_number": issue_number,
        "items_issued": issued_summary
    }

def replenish_inventory_stock(cursor: Any, item_id: int, quantity: int, reason: str = "Goods Receipt Acceptance"):
    """
    Point 13: Called ONLY when received goods are inspected, accepted,
    and routed specifically to 'Store Stock'.
    """
    now_str = datetime.now().isoformat()
    cursor.execute("""
        UPDATE inventory
        SET available_quantity = available_quantity + ?,
            last_updated = ?
        WHERE item_id = ?
    """, (quantity, now_str, item_id))

# Alias for backward compatibility
add_inventory_stock = replenish_inventory_stock

def deduct_inventory_stock(cursor: Any, item_id: int, quantity: int, reason: str = "Direct Store Deduction"):
    """
    Direct stock deduction helper.
    """
    now_str = datetime.now().isoformat()
    cursor.execute("""
        UPDATE inventory
        SET available_quantity = MAX(0, available_quantity - ?),
            last_updated = ?
        WHERE item_id = ?
    """, (quantity, now_str, item_id))
