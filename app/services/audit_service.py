from datetime import datetime
from typing import Optional, Any
import json
from app.database import get_db_connection

def log_audit(
    conn_or_cursor: Any,
    user_id: Optional[int],
    user_name: str,
    user_role: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    details: Optional[Any] = None
):
    """
    Records an immutable audit entry in the audit_logs table.
    Can accept either a database connection or cursor.
    """
    now_str = datetime.now().isoformat()
    details_str = json.dumps(details) if isinstance(details, (dict, list)) else str(details or "")

    sql = """
        INSERT INTO audit_logs (user_id, user_name, user_role, action, entity_type, entity_id, details, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    params = (user_id, user_name, user_role, action, entity_type, str(entity_id or ""), details_str, now_str)

    if hasattr(conn_or_cursor, "execute"):
        conn_or_cursor.execute(sql, params)
    else:
        conn = get_db_connection()
        conn.execute(sql, params)
        conn.commit()
        conn.close()
