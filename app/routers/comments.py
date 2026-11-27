from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from datetime import datetime
from app.models.schemas import CommentCreate, CommentModeration
from app.services.jwt_auth import get_current_user, require_roles
from app.services.audit_service import log_audit
from app.services.notification_service import create_notification
from app.config import ROLE_ADMIN, ROLE_VENDOR, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF
from app.database import get_db_connection

router = APIRouter(prefix="/api/comments", tags=["Controlled Comments & Moderation"])

@router.get("/request/{request_id}")
def get_comments_for_request(request_id: int, current_user: dict = Depends(get_current_user)):
    """
    Controlled Communication Rule:
    - Admin: can see all comments (Approved, Pending Admin Moderation, Rejected)
    - Department Head & Staff: can see:
        * All Department comments
        * All Admin comments
        * Vendor comments ONLY IF status == 'Approved'
    - Vendor: can see:
        * Admin comments directed to vendors
        * Their own vendor comments (regardless of moderation status)
        * Must NOT see internal department discussions!
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, u.full_name as author_name, u.role as author_role
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.request_id = ?
        ORDER BY c.created_at ASC
    """, (request_id,))
    all_comments = [dict(row) for row in cursor.fetchall()]
    conn.close()

    filtered = []
    user_role = current_user["role"]
    user_id = current_user["id"]

    for c in all_comments:
        c_role = c["user_role"]
        c_status = c["status"]

        if user_role == ROLE_ADMIN:
            filtered.append(c)
        elif user_role in (ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
            if c_role in (ROLE_ADMIN, ROLE_DEPT_HEAD, ROLE_DEPT_STAFF):
                filtered.append(c)
            elif c_role == ROLE_VENDOR and c_status == "Approved":
                filtered.append(c)
        elif user_role == ROLE_VENDOR:
            if c["user_id"] == user_id:
                filtered.append(c)
            elif c_role == ROLE_ADMIN:
                filtered.append(c)

    return filtered

@router.post("")
def add_comment(payload: CommentCreate, current_user: dict = Depends(get_current_user)):
    """
    Submits a comment.
    - If user is Vendor: comment status = 'Pending Admin Moderation'
    - If user is Admin or Department: comment status = 'Approved'
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    cursor.execute("""
        SELECT pr.id, pr.request_number, pr.assigned_vendor_id, pr.department_id, pr.submitted_by_user_id
        FROM procurement_requests pr
        WHERE pr.id = ?
    """, (payload.request_id,))
    req = cursor.fetchone()
    if not req:
        conn.close()
        raise HTTPException(status_code=404, detail="Request not found")

    user_role = current_user["role"]

    if user_role == ROLE_VENDOR:
        status_val = "Pending Admin Moderation"
    else:
        status_val = "Approved"

    cursor.execute("""
        INSERT INTO comments (
            request_id, user_id, user_role, user_name, comment_text, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        payload.request_id, current_user["id"], user_role, current_user["full_name"],
        payload.comment_text, status_val, now_str
    ))
    comment_id = cursor.lastrowid

    log_audit(
        cursor, current_user["id"], current_user["full_name"], user_role,
        "POST_COMMENT", "Comment", str(comment_id),
        {"request_number": req["request_number"], "status": status_val}
    )

    if user_role == ROLE_VENDOR:
        # Notify Admin that a vendor comment awaits moderation
        create_notification(
            cursor, role=ROLE_ADMIN,
            title=f"Vendor Comment Pending Moderation: {req['request_number']}",
            message=f"{current_user['full_name']} posted a comment requiring Admin approval before department viewing.",
            notif_type="warning", link=f"/requests/{payload.request_id}"
        )
    else:
        # Notify counterpart
        notify_role = ROLE_ADMIN if user_role != ROLE_ADMIN else None
        if notify_role:
            create_notification(
                cursor, role=notify_role,
                title=f"New Comment on {req['request_number']}",
                message=f"{current_user['full_name']}: {payload.comment_text[:60]}...",
                notif_type="info", link=f"/requests/{payload.request_id}"
            )

    conn.commit()
    conn.close()

    return {
        "message": "Comment submitted successfully.",
        "comment_id": comment_id,
        "status": status_val,
        "is_moderated": status_val == "Pending Admin Moderation"
    }

@router.post("/{comment_id}/moderate", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def moderate_comment(comment_id: int, payload: CommentModeration, current_user: dict = Depends(get_current_user)):
    """
    Admin moderates a vendor comment:
    - APPROVE: makes the comment visible to the department.
    - REJECT: keeps it hidden from department, records admin reason visible to vendor.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM comments WHERE id = ?", (comment_id,))
    comm = cursor.fetchone()
    if not comm:
        conn.close()
        raise HTTPException(status_code=404, detail="Comment not found")

    action = payload.action.upper()
    admin_reason = payload.admin_reason or ""

    if action == "APPROVE":
        new_status = "Approved"
    elif action == "REJECT":
        new_status = "Rejected"
    else:
        conn.close()
        raise HTTPException(status_code=400, detail="Invalid action. Must be APPROVE or REJECT.")

    cursor.execute("""
        UPDATE comments
        SET status = ?, admin_review_reason = ?
        WHERE id = ?
    """, (new_status, admin_reason, comment_id))

    log_audit(
        cursor, current_user["id"], current_user["full_name"], current_user["role"],
        f"MODERATE_COMMENT_{action}", "Comment", str(comment_id),
        {"action": action, "admin_reason": admin_reason}
    )

    # Notify Vendor of outcome
    create_notification(
        cursor, user_id=comm["user_id"],
        title=f"Your comment was {new_status.lower()}",
        message=f"Admin {action.lower()}d your comment. {('Reason: ' + admin_reason) if admin_reason else ''}",
        notif_type="info" if action == "APPROVE" else "warning",
        link=f"/requests/{comm['request_id']}"
    )

    conn.commit()
    conn.close()
    return {"message": f"Comment {new_status.lower()} successfully."}
