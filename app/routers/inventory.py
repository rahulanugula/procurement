from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import ItemCreate, ItemUpdate, StockUpdate
from app.services.jwt_auth import get_current_user, require_roles
from app.services.inventory_service import get_inventory_items, get_low_stock_alerts
from app.services.audit_service import log_audit
from app.config import ROLE_ADMIN, ROLES_INTERNAL
from app.database import get_db_connection

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

@router.get("")
def list_inventory(category: Optional[str] = None, low_stock_only: bool = False, current_user: dict = Depends(get_current_user)):
    items = get_inventory_items()
    if category:
        items = [i for i in items if i["category"].lower() == category.lower()]
    if low_stock_only:
        items = [i for i in items if i["is_low_stock"]]
    return items

@router.get("/categories")
def list_categories(current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT category FROM items ORDER BY category ASC")
    cats = [row["category"] for row in cursor.fetchall()]
    conn.close()
    return cats

@router.get("/low-stock-alerts")
def low_stock_alerts(current_user: dict = Depends(get_current_user)):
    return get_low_stock_alerts()

@router.get("/{item_id}")
def get_item_detail(item_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT i.id, i.name, i.category, i.description, i.unit_of_measurement, i.min_stock_level,
               COALESCE(inv.available_quantity, 0) as available_quantity,
               COALESCE(inv.reserved_quantity, 0) as reserved_quantity,
               COALESCE(inv.location, 'Main Store') as location,
               inv.last_updated
        FROM items i
        LEFT JOIN inventory inv ON i.id = inv.item_id
        WHERE i.id = ?
    """, (item_id,))
    item = cursor.fetchone()
    if not item:
        conn.close()
        raise HTTPException(status_code=404, detail="Item not found")

    item_dict = dict(item)

    # Associated vendors
    cursor.execute("""
        SELECT v.id, v.vendor_name, v.company_name, v.vendor_rating, vp.standard_price, vp.lead_time_days
        FROM vendors v
        JOIN vendor_products vp ON v.id = vp.vendor_id
        WHERE vp.item_id = ?
    """, (item_id,))
    item_dict["associated_vendors"] = [dict(v) for v in cursor.fetchall()]

    # Procurement history
    cursor.execute("""
        SELECT poi.quantity, poi.unit_price, poi.total_price, po.po_number, po.approval_date, po.order_status,
               v.vendor_name, d.name as department_name
        FROM purchase_order_items poi
        JOIN purchase_orders po ON poi.po_id = po.id
        JOIN vendors v ON po.vendor_id = v.id
        JOIN departments d ON po.department_id = d.id
        WHERE poi.item_name = ?
        ORDER BY po.created_at DESC
    """, (item_dict["name"],))
    item_dict["procurement_history"] = [dict(h) for h in cursor.fetchall()]

    conn.close()
    return item_dict

@router.post("", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def create_item(payload: ItemCreate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    try:
        cursor.execute("""
            INSERT INTO items (name, category, description, unit_of_measurement, min_stock_level, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (payload.name, payload.category, payload.description, payload.unit_of_measurement, payload.min_stock_level, now_str))
        item_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO inventory (item_id, available_quantity, reserved_quantity, location, last_updated)
            VALUES (?, ?, 0, ?, ?)
        """, (item_id, payload.initial_stock, payload.location or "Main Store", now_str))

        if payload.associated_vendor_ids:
            for v_id in payload.associated_vendor_ids:
                cursor.execute("""
                    INSERT OR IGNORE INTO vendor_products (vendor_id, item_id, standard_price, lead_time_days)
                    VALUES (?, ?, 0.0, 3)
                """, (v_id, item_id))

        log_audit(
            cursor, current_user["id"], current_user["full_name"], current_user["role"],
            "CREATE_ITEM", "Item", str(item_id),
            {"name": payload.name, "category": payload.category, "initial_stock": payload.initial_stock}
        )
        conn.commit()
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Could not create item: {str(e)}")

    conn.close()
    return {"message": "Item added successfully", "id": item_id}

@router.put("/{item_id}", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def update_item(item_id: int, payload: ItemUpdate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM items WHERE id = ?", (item_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Item not found")

    updates = []
    params = []
    if payload.name is not None:
        updates.append("name = ?")
        params.append(payload.name)
    if payload.category is not None:
        updates.append("category = ?")
        params.append(payload.category)
    if payload.description is not None:
        updates.append("description = ?")
        params.append(payload.description)
    if payload.unit_of_measurement is not None:
        updates.append("unit_of_measurement = ?")
        params.append(payload.unit_of_measurement)
    if payload.min_stock_level is not None:
        updates.append("min_stock_level = ?")
        params.append(payload.min_stock_level)

    if updates:
        params.append(item_id)
        cursor.execute(f"UPDATE items SET {', '.join(updates)} WHERE id = ?", params)

    if payload.location is not None:
        cursor.execute("UPDATE inventory SET location = ? WHERE item_id = ?", (payload.location, item_id))

    if payload.associated_vendor_ids is not None:
        cursor.execute("DELETE FROM vendor_products WHERE item_id = ?", (item_id,))
        for v_id in payload.associated_vendor_ids:
            cursor.execute("""
                INSERT OR IGNORE INTO vendor_products (vendor_id, item_id, standard_price, lead_time_days)
                VALUES (?, ?, 0.0, 3)
            """, (v_id, item_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "UPDATE_ITEM", "Item", str(item_id), payload.model_dump(exclude_unset=True)
    )
    conn.commit()
    conn.close()
    return {"message": "Item updated successfully"}

@router.delete("/{item_id}", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def delete_item(item_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM items WHERE id = ?", (item_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Item not found")

    cursor.execute("DELETE FROM items WHERE id = ?", (item_id,))
    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "DELETE_ITEM", "Item", str(item_id), {"item_name": row["name"]}
    )
    conn.commit()
    conn.close()
    return {"message": f"Item {row['name']} deleted successfully"}

@router.post("/{item_id}/stock", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def update_stock(item_id: int, payload: StockUpdate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT i.name, inv.available_quantity FROM items i LEFT JOIN inventory inv ON i.id = inv.item_id WHERE i.id = ?", (item_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Item not found")

    old_qty = row["available_quantity"] or 0
    now_str = datetime.now().isoformat()

    cursor.execute("""
        UPDATE inventory
        SET available_quantity = ?,
            location = COALESCE(?, location),
            last_updated = ?
        WHERE item_id = ?
    """, (payload.available_quantity, payload.location, now_str, item_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "UPDATE_STOCK", "Inventory", str(item_id),
        {"item_name": row["name"], "old_qty": old_qty, "new_qty": payload.available_quantity, "reason": payload.reason}
    )
    conn.commit()
    conn.close()
    return {"message": f"Stock updated from {old_qty} to {payload.available_quantity} units"}
