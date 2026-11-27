from fastapi import APIRouter, HTTPException, status, Depends
from app.models.schemas import LoginRequest, TokenResponse, UserResponse
from app.services.auth_service import verify_password
from app.services.jwt_auth import create_access_token, get_current_user
from app.database import get_db_connection

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.username, u.email, u.hashed_password, u.full_name, u.role,
               u.department_id, u.vendor_id, d.name as department_name, v.vendor_name, v.company_name
        FROM users u
        LEFT JOIN departments d ON u.department_id = d.id
        LEFT JOIN vendors v ON u.vendor_id = v.id
        WHERE u.username = ? OR u.email = ?
    """, (payload.username, payload.username))
    user = cursor.fetchone()
    conn.close()

    if not user or not verify_password(payload.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )

    access_token = create_access_token(data={"sub": user["username"], "role": user["role"]})
    user_dict = dict(user)
    del user_dict["hashed_password"]

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_dict
    }

@router.get("/me", response_model=UserResponse)
def get_profile(current_user: dict = Depends(get_current_user)):
    return current_user

@router.get("/demo-users")
def get_demo_users():
    """Returns pre-configured demo users for easy role testing and switching."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.username, u.full_name, u.role, u.department_id, u.vendor_id,
               d.name as department_name, v.vendor_name, v.company_name
        FROM users u
        LEFT JOIN departments d ON u.department_id = d.id
        LEFT JOIN vendors v ON u.vendor_id = v.id
        ORDER BY u.role, u.username
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows
