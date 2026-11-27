from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import VendorCreate, VendorUpdate
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.config import ROLE_ADMIN, ROLE_VENDOR
from app.database import get_db_connection

router = APIRouter(prefix="/api/vendors", tags=["Vendors"])

@router.get("")
def list_vendors(category: Optional[str] = None, status: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = "SELECT * FROM vendors WHERE 1=1"
    params = []
    if category:
        query += " AND product_category = ?"
        params.append(category)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY vendor_name ASC"

    cursor.execute(query, params)
    vendors = [dict(v) for v in cursor.fetchall()]

    for v in vendors:
        cursor.execute("""
            SELECT i.id, i.name, i.category, vp.standard_price, vp.lead_time_days
            FROM vendor_products vp
            JOIN items i ON vp.item_id = i.id
            WHERE vp.vendor_id = ?
        """, (v["id"],))
        v["associated_items"] = [dict(it) for it in cursor.fetchall()]

    conn.close()
    return vendors

@router.get("/{vendor_id}")
def get_vendor(vendor_id: int, current_user: dict = Depends(get_current_user)):
    # Vendor role can only see their own profile
    if current_user["role"] == ROLE_VENDOR and current_user.get("vendor_id") != vendor_id:
        raise HTTPException(status_code=403, detail="Unauthorized access to another vendor's profile")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,))
    vendor = cursor.fetchone()
    if not vendor:
        conn.close()
        raise HTTPException(status_code=404, detail="Vendor not found")

    v_dict = dict(vendor)
    cursor.execute("""
        SELECT i.id, i.name, i.category, vp.standard_price, vp.lead_time_days, vp.notes
        FROM vendor_products vp
        JOIN items i ON vp.item_id = i.id
        WHERE vp.vendor_id = ?
    """, (vendor_id,))
    v_dict["associated_items"] = [dict(it) for it in cursor.fetchall()]

    # Performance history summary
    cursor.execute("""
        SELECT COUNT(*) as total_pos,
               COALESCE(SUM(total_amount), 0.0) as total_volume,
               SUM(CASE WHEN order_status = 'Completed' THEN 1 ELSE 0 END) as completed_orders
        FROM purchase_orders
        WHERE vendor_id = ?
    """, (vendor_id,))
    v_dict["stats"] = dict(cursor.fetchone())

    conn.close()
    return v_dict

@router.post("", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def create_vendor(payload: VendorCreate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    try:
        cursor.execute("""
            INSERT INTO vendors (
                vendor_name, company_name, contact_person, email, phone,
                address, products_supplied, product_category, quoted_price,
                delivery_time, vendor_rating, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            payload.vendor_name, payload.company_name, payload.contact_person, payload.email, payload.phone,
            payload.address, payload.products_supplied, payload.product_category, payload.quoted_price,
            payload.delivery_time, payload.vendor_rating, payload.status or "Active", now_str
        ))
        vendor_id = cursor.lastrowid

        if payload.item_ids:
            for i_id in payload.item_ids:
                cursor.execute("""
                    INSERT OR IGNORE INTO vendor_products (vendor_id, item_id, standard_price, lead_time_days)
                    VALUES (?, ?, ?, 3)
                """, (vendor_id, i_id, payload.quoted_price or 0.0))

        log_audit(
            cursor, current_user["id"], current_user["full_name"], current_user["role"],
            "CREATE_VENDOR", "Vendor", str(vendor_id), {"vendor_name": payload.vendor_name, "company": payload.company_name}
        )
        conn.commit()
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Could not register vendor: {str(e)}")

    conn.close()
    return {"message": "Vendor registered successfully", "id": vendor_id}

@router.put("/{vendor_id}", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def update_vendor(vendor_id: int, payload: VendorUpdate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Vendor not found")

    updates = []
    params = []
    fields = [
        "vendor_name", "company_name", "contact_person", "email", "phone",
        "address", "products_supplied", "product_category", "quoted_price",
        "delivery_time", "vendor_rating", "status"
    ]
    for field in fields:
        val = getattr(payload, field, None)
        if val is not None:
            updates.append(f"{field} = ?")
            params.append(val)

    if updates:
        params.append(vendor_id)
        cursor.execute(f"UPDATE vendors SET {', '.join(updates)} WHERE id = ?", params)

    if payload.item_ids is not None:
        cursor.execute("DELETE FROM vendor_products WHERE vendor_id = ?", (vendor_id,))
        for i_id in payload.item_ids:
            cursor.execute("""
                INSERT OR IGNORE INTO vendor_products (vendor_id, item_id, standard_price, lead_time_days)
                VALUES (?, ?, 0.0, 3)
            """, (vendor_id, i_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "UPDATE_VENDOR", "Vendor", str(vendor_id), payload.model_dump(exclude_unset=True)
    )
    conn.commit()
    conn.close()
    return {"message": "Vendor record updated successfully"}

@router.get("/recommendations/{item_id}")
def recommend_vendors_for_item(item_id: int, current_user: dict = Depends(get_current_user)):
    """
    Ranks suitable active vendors for a given catalog item based on:
    1) Product pairing match
    2) Vendor rating (higher is better)
    3) Quoted price (lower is better)
    4) Lead time
    NOTE: Does not automatically select or contact vendors.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT v.id, v.vendor_name, v.company_name, v.contact_person, v.email, v.phone,
               v.vendor_rating, v.status, vp.standard_price, vp.lead_time_days, vp.notes
        FROM vendors v
        JOIN vendor_products vp ON v.id = vp.vendor_id
        WHERE vp.item_id = ? AND v.status = 'Active'
        ORDER BY v.vendor_rating DESC, vp.standard_price ASC
    """, (item_id,))
    recommendations = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return {
        "item_id": item_id,
        "recommendations": recommendations,
        "disclaimer": "Advisory recommendation only. Admin must review and explicitly select vendor."
    }
