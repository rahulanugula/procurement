from fastapi import APIRouter, HTTPException, status, Depends
from typing import List, Optional
from app.services.jwt_auth import get_current_user, require_roles
from app.config import ROLE_ADMIN
from app.database import get_db_connection

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])

@router.get("", dependencies=[Depends(require_roles([ROLE_ADMIN]))])
def list_audit_logs(
    entity_type: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 100,
    current_user: dict = Depends(get_current_user)
):
    conn = get_db_connection()
    cursor = conn.cursor()
    query = "SELECT * FROM audit_logs WHERE 1=1"
    params = []

    if entity_type:
        query += " AND entity_type = ?"
        params.append(entity_type)
    if action:
        query += " AND action LIKE ?"
        params.append(f"%{action}%")

    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    cursor.execute(query, params)
    logs = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return logs
