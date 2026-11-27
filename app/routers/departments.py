from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import DepartmentCreate, DepartmentUpdate
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.config import ROLE_ADMIN, ROLES_INTERNAL
from app.database import get_db_connection

router = APIRouter(prefix="/api/departments", tags=["Departments"])

@router.get("")
def list_departments(current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.id, d.name, d.code, d.head_user_id, d.budget, d.description, d.created_at,
               u.full_name as head_name, u.email as head_email,
               (SELECT COUNT(*) FROM users WHERE department_id = d.id) as staff_count,
               (SELECT COUNT(*) FROM procurement_requests WHERE department_id = d.id) as request_count,
               (SELECT COALESCE(SUM(po.total_amount), 0.0) 
                FROM purchase_orders po 
                WHERE po.department_id = d.id AND po.order_status IN ('Approved', 'Sent to Vendor', 'Vendor Accepted', 'Processing', 'Shipped', 'Delivered', 'Completed')) as total_spending
        FROM departments d
        LEFT JOIN users u ON d.head_user_id = u.id
        ORDER BY d.name ASC
    """)
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows

@router.get("/{dept_id}")
def get_department(dept_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.id, d.name, d.code, d.head_user_id, d.budget, d.description, d.created_at,
               u.full_name as head_name, u.email as head_email
        FROM departments d
        LEFT JOIN users u ON d.head_user_id = u.id
        WHERE d.id = ?
    """, (dept_id,))
    dept = cursor.fetchone()
    if not dept:
        conn.close()
        raise HTTPException(status_code=404, detail="Department not found")

    cursor.execute("""
        SELECT id, username, email, full_name, role
        FROM users
        WHERE department_id = ?
        ORDER BY role, full_name
    """, (dept_id,))
    staff = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
        SELECT COALESCE(SUM(total_amount), 0.0) as committed_spend
        FROM purchase_orders
        WHERE department_id = ? AND order_status IN ('Approved', 'Sent to Vendor', 'Vendor Accepted', 'Processing', 'Shipped', 'Delivered', 'Completed')
    """, (dept_id,))
    spend_row = cursor.fetchone()
    committed_spend = spend_row["committed_spend"] if spend_row else 0.0

    dept_dict = dict(dept)
    dept_dict["staff"] = staff
    dept_dict["committed_spend"] = committed_spend
    dept_dict["remaining_budget"] = max(0.0, dept_dict["budget"] - committed_spend)

    conn.close()
    return dept_dict

@router.post("", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def create_department(payload: DepartmentCreate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    try:
        cursor.execute("""
            INSERT INTO departments (name, code, budget, description, head_user_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (payload.name, payload.code, payload.budget, payload.description, payload.head_user_id, now_str))
        new_id = cursor.lastrowid

        # If a head is designated, update their department
        if payload.head_user_id:
            cursor.execute("UPDATE users SET department_id = ? WHERE id = ?", (new_id, payload.head_user_id))

        log_audit(
            cursor, current_user["id"], current_user["full_name"], current_user["role"],
            "CREATE_DEPARTMENT", "Department", str(new_id),
            {"name": payload.name, "code": payload.code, "budget": payload.budget}
        )
        conn.commit()
    except Exception as e:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Could not create department: {str(e)}")

    conn.close()
    return {"message": "Department created successfully", "id": new_id}

@router.put("/{dept_id}", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def update_department(dept_id: int, payload: DepartmentUpdate, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM departments WHERE id = ?", (dept_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Department not found")

    updates = []
    params = []
    if payload.name is not None:
        updates.append("name = ?")
        params.append(payload.name)
    if payload.code is not None:
        updates.append("code = ?")
        params.append(payload.code)
    if payload.budget is not None:
        updates.append("budget = ?")
        params.append(payload.budget)
    if payload.description is not None:
        updates.append("description = ?")
        params.append(payload.description)
    if payload.head_user_id is not None:
        updates.append("head_user_id = ?")
        params.append(payload.head_user_id)
        # Update user's department as well
        cursor.execute("UPDATE users SET department_id = ? WHERE id = ?", (dept_id, payload.head_user_id))

    if updates:
        params.append(dept_id)
        cursor.execute(f"UPDATE departments SET {', '.join(updates)} WHERE id = ?", params)
        log_audit(
            cursor, current_user["id"], current_user["full_name"], current_user["role"],
            "UPDATE_DEPARTMENT", "Department", str(dept_id), payload.model_dump(exclude_unset=True)
        )
        conn.commit()

    conn.close()
    return {"message": "Department updated successfully"}

@router.post("/{dept_id}/assign-staff", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def assign_staff(dept_id: int, user_id: int, role: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM departments WHERE id = ?", (dept_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Department not found")

    cursor.execute("SELECT id, role FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    new_role = role or user["role"]
    cursor.execute("UPDATE users SET department_id = ?, role = ? WHERE id = ?", (dept_id, new_role, user_id))
    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        "ASSIGN_DEPT_STAFF", "User", str(user_id), {"department_id": dept_id, "new_role": new_role}
    )
    conn.commit()
    conn.close()
    return {"message": "Staff member assigned successfully"}

@router.get("/{dept_id}/requests")
def get_department_requests(dept_id: int, current_user: dict = Depends(get_current_user)):
    # Validate authorization: Admin can see any; Department members only their department
    if current_user["role"] != ROLE_ADMIN and current_user.get("department_id") != dept_id:
        raise HTTPException(status_code=403, detail="Unauthorized to view this department's requests")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pr.*, u.full_name as submitter_name, d.name as department_name, v.vendor_name as assigned_vendor_name
        FROM procurement_requests pr
        JOIN users u ON pr.submitted_by_user_id = u.id
        JOIN departments d ON pr.department_id = d.id
        LEFT JOIN vendors v ON pr.assigned_vendor_id = v.id
        WHERE pr.department_id = ?
        ORDER BY pr.created_at DESC
    """, (dept_id,))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows
