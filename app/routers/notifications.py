from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from app.services.jwt_auth import get_current_user
from app.database import get_db_connection

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])

@router.get("")
def get_notifications(unread_only: bool = False, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT * FROM notifications
        WHERE (user_id = ? OR role = ?)
    """
    params = [current_user["id"], current_user["role"]]

    if unread_only:
        query += " AND is_read = 0"

    query += " ORDER BY created_at DESC LIMIT 50"
    cursor.execute(query, params)
    notifs = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return notifs

@router.post("/{notif_id}/read")
def mark_notification_read(notif_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE notifications
        SET is_read = 1
        WHERE id = ? AND (user_id = ? OR role = ?)
    """, (notif_id, current_user["id"], current_user["role"]))
    conn.commit()
    conn.close()
    return {"message": "Notification marked as read"}

@router.post("/mark-all-read")
def mark_all_read(current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE notifications
        SET is_read = 1
        WHERE user_id = ? OR role = ?
    """, (current_user["id"], current_user["role"]))
    conn.commit()
    conn.close()
    return {"message": "All notifications marked as read"}
