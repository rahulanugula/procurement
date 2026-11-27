from fastapi import APIRouter, HTTPException, status, Depends
from typing import Dict, Any
from app.services.jwt_auth import get_current_user
from app.config import ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF, ROLE_VENDOR
from app.database import get_db_connection

router = APIRouter(prefix="/api/analytics", tags=["Dashboards & Analytics"])

@router.get("/summary")
def get_dashboard_summary(current_user: dict = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_db_connection()
    cursor = conn.cursor()
    role = current_user["role"]

    if role == ROLE_ADMIN:
        # Admin KPI metrics
        cursor.execute("SELECT COUNT(*) FROM procurement_requests")
        total_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE status = 'Pending Admin Review'")
        pending_approvals = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE status IN ('Approved Inquiry Sent', 'Quotation Received', 'Purchase Order Generated', 'Fulfilled from Stock', 'Completed')")
        approved_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE status = 'Rejected by Admin'")
        rejected_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM vendors WHERE status = 'Active'")
        active_vendors = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders")
        total_pos = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders WHERE order_status IN ('Sent to Vendor', 'Vendor Accepted', 'Processing', 'Shipped')")
        pending_deliveries = cursor.fetchone()[0]

        cursor.execute("SELECT COALESCE(SUM(total_amount), 0.0) FROM purchase_orders WHERE order_status != 'Cancelled'")
        total_spend = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM quotations WHERE status = 'Pending Admin Moderation'")
        pending_moderation_quotes = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM comments WHERE status = 'Pending Admin Moderation'")
        pending_moderation_comments = cursor.fetchone()[0]

        # Department-wise procurement spending & counts
        cursor.execute("""
            SELECT d.id, d.name, d.code, d.budget,
                   COUNT(DISTINCT pr.id) as request_count,
                   COALESCE(SUM(po.total_amount), 0.0) as actual_spend
            FROM departments d
            LEFT JOIN procurement_requests pr ON d.id = pr.department_id
            LEFT JOIN purchase_orders po ON d.id = po.department_id AND po.order_status != 'Cancelled'
            GROUP BY d.id
            ORDER BY actual_spend DESC
        """)
        dept_stats = [dict(r) for r in cursor.fetchall()]

        # Monthly spending data
        cursor.execute("""
            SELECT substr(created_at, 1, 7) as month_key,
                   COALESCE(SUM(total_amount), 0.0) as month_spend,
                   COUNT(*) as po_count
            FROM purchase_orders
            WHERE order_status != 'Cancelled'
            GROUP BY month_key
            ORDER BY month_key ASC
        """)
        monthly_spend = [dict(r) for r in cursor.fetchall()]

        # Status distribution
        cursor.execute("""
            SELECT status, COUNT(*) as count
            FROM procurement_requests
            GROUP BY status
        """)
        status_dist = [dict(r) for r in cursor.fetchall()]

        # Top requested items
        cursor.execute("""
            SELECT item_name, SUM(requested_quantity) as total_qty, COUNT(*) as request_freq
            FROM request_items
            GROUP BY item_name
            ORDER BY total_qty DESC LIMIT 5
        """)
        top_items = [dict(r) for r in cursor.fetchall()]

        conn.close()
        return {
            "role": ROLE_ADMIN,
            "kpis": {
                "total_requests": total_requests,
                "pending_approvals": pending_approvals,
                "approved_requests": approved_requests,
                "rejected_requests": rejected_requests,
                "active_vendors": active_vendors,
                "total_pos": total_pos,
                "pending_deliveries": pending_deliveries,
                "total_spend": total_spend,
                "pending_moderation_quotes": pending_moderation_quotes,
                "pending_moderation_comments": pending_moderation_comments
            },
            "dept_stats": dept_stats,
            "monthly_spend": monthly_spend,
            "status_dist": status_dist,
            "top_items": top_items
        }

    elif role in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
        dept_id = current_user.get("department_id")
        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE department_id = ?", (dept_id,))
        my_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE department_id = ? AND status = 'Pending Admin Review'", (dept_id,))
        pending_approvals = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE department_id = ? AND status IN ('Approved Inquiry Sent', 'Quotation Received', 'Purchase Order Generated', 'Fulfilled from Stock', 'Completed')", (dept_id,))
        approved_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE department_id = ? AND status = 'Rejected by Admin'", (dept_id,))
        rejected_requests = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders WHERE department_id = ? AND order_status = 'Completed'", (dept_id,))
        delivered_items = cursor.fetchone()[0]

        cursor.execute("SELECT budget FROM departments WHERE id = ?", (dept_id,))
        dept_row = cursor.fetchone()
        budget = dept_row["budget"] if dept_row else 0.0

        cursor.execute("SELECT COALESCE(SUM(total_amount), 0.0) FROM purchase_orders WHERE department_id = ? AND order_status != 'Cancelled'", (dept_id,))
        total_spend = cursor.fetchone()[0]

        # Recent department requests
        cursor.execute("""
            SELECT pr.*, u.full_name as submitter_name
            FROM procurement_requests pr
            JOIN users u ON pr.submitted_by_user_id = u.id
            WHERE pr.department_id = ?
            ORDER BY pr.created_at DESC LIMIT 10
        """, (dept_id,))
        recent_requests = [dict(r) for r in cursor.fetchall()]

        conn.close()
        return {
            "role": role,
            "kpis": {
                "my_requests": my_requests,
                "pending_approvals": pending_approvals,
                "approved_requests": approved_requests,
                "rejected_requests": rejected_requests,
                "delivered_items": delivered_items,
                "department_budget": budget,
                "total_spend": total_spend,
                "budget_remaining": max(0.0, budget - total_spend)
            },
            "recent_requests": recent_requests
        }

    elif role == ROLE_VENDOR:
        vendor_id = current_user.get("vendor_id")
        cursor.execute("SELECT COUNT(*) FROM procurement_requests WHERE assigned_vendor_id = ? AND status = 'Approved Inquiry Sent'", (vendor_id,))
        assigned_inquiries = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM quotations WHERE vendor_id = ? AND status = 'Pending Admin Moderation'", (vendor_id,))
        pending_quotations = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders WHERE vendor_id = ? AND order_status = 'Sent to Vendor'", (vendor_id,))
        new_pos = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders WHERE vendor_id = ? AND order_status IN ('Vendor Accepted', 'Processing', 'Shipped')", (vendor_id,))
        active_orders = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM purchase_orders WHERE vendor_id = ? AND order_status = 'Completed'", (vendor_id,))
        completed_orders = cursor.fetchone()[0]

        cursor.execute("SELECT COALESCE(SUM(total_amount), 0.0) FROM purchase_orders WHERE vendor_id = ? AND order_status != 'Cancelled'", (vendor_id,))
        total_earnings = cursor.fetchone()[0]

        conn.close()
        return {
            "role": ROLE_VENDOR,
            "kpis": {
                "assigned_inquiries": assigned_inquiries,
                "pending_quotations": pending_quotations,
                "new_pos": new_pos,
                "active_orders": active_orders,
                "completed_orders": completed_orders,
                "total_earnings": total_earnings
            }
        }

    conn.close()
    return {"role": role, "kpis": {}}
