import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = "/tmp/procurement.db" if os.environ.get("VERCEL") else str(BASE_DIR / "procurement.db")
DB_PATH = os.environ.get("PROCUREMENT_DB_PATH", DEFAULT_DB_PATH)

SECRET_KEY = os.environ.get("SECRET_KEY", "school-procurement-secret-key-super-secure-2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

# Role definitions (Point 17: conceptually distinguish roles)
ROLE_ADMIN = "Admin"
ROLE_DEPT_HEAD = "Department Head"
ROLE_DEPT_STAFF = "Department Staff"
ROLE_STORE = "Store Manager"
ROLE_FINANCE = "Finance Officer"
ROLE_INSPECTOR = "Technical Inspector"
ROLE_VENDOR = "Vendor"

ROLES_ALL = [
    ROLE_ADMIN,
    ROLE_DEPT_HEAD,
    ROLE_DEPT_STAFF,
    ROLE_STORE,
    ROLE_FINANCE,
    ROLE_INSPECTOR,
    ROLE_VENDOR
]

ROLES_INTERNAL = [
    ROLE_ADMIN,
    ROLE_DEPT_HEAD,
    ROLE_DEPT_STAFF,
    ROLE_STORE,
    ROLE_FINANCE,
    ROLE_INSPECTOR
]

# Procurement routes (Point 6)
ROUTE_DIRECT = "Direct Purchase"
ROUTE_RFQ = "Standard RFQ"
ROUTE_EMERGENCY = "Emergency Purchase"
ROUTE_CONTRACT = "Existing Contract"
ALL_PROCUREMENT_ROUTES = [ROUTE_DIRECT, ROUTE_RFQ, ROUTE_EMERGENCY, ROUTE_CONTRACT]

# Destinations after Goods Receipt & Acceptance (Point 13 & 16)
DEST_STORE = "Store Stock"
DEST_DEPT = "Direct to Department"
DEST_ASSET = "Asset Register"
DEST_SERVICE = "Service Completed"
ALL_DESTINATIONS = [DEST_STORE, DEST_DEPT, DEST_ASSET, DEST_SERVICE]

# Requirement Types (Point 1 & 16)
REQ_TYPE_GOODS = "Goods"
REQ_TYPE_SERVICE = "Service"
ALL_REQ_TYPES = [REQ_TYPE_GOODS, REQ_TYPE_SERVICE]
