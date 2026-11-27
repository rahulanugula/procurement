from datetime import datetime
from typing import Optional, Any
from app.database import get_db_connection

def create_notification(
    conn_or_cursor: Any,
    user_id: Optional[int] = None,
    role: Optional[str] = None,
    title: str = "",
    message: str = "",
    notif_type: str = "info",
    link: Optional[str] = None
):
    """
    Emits a system notification for an individual user or all users possessing a specific role.
    """
    now_str = datetime.now().isoformat()
    sql = """
        INSERT INTO notifications (user_id, role, title, message, type, link, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 0, ?)
    """
    params = (user_id, role, title, message, notif_type, link, now_str)

    if hasattr(conn_or_cursor, "execute"):
        conn_or_cursor.execute(sql, params)
    else:
        conn = get_db_connection()
        conn.execute(sql, params)
        conn.commit()
        conn.close()
