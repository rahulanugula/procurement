import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.database import init_db
from app.seed_data import seed_all
from app.routers import (
    auth, departments, inventory, vendors,
    requests, quotations, purchase_orders,
    comments, notifications, analytics, ai, audit,
    requirements, purchase_requisitions, receipts_and_invoices
)

app = FastAPI(
    title="AI-Powered School Procurement Management Platform",
    description="Role-based School Procurement Management Platform with AI Request Intelligence and Strict Approval Workflows",
    version="2.0.0"
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include all API Routers
app.include_router(auth.router)
app.include_router(departments.router)
app.include_router(inventory.router)
app.include_router(vendors.router)
app.include_router(requirements.router)
app.include_router(purchase_requisitions.router)
app.include_router(receipts_and_invoices.router)
app.include_router(requests.router)
app.include_router(quotations.router)
app.include_router(purchase_orders.router)
app.include_router(comments.router)
app.include_router(notifications.router)
app.include_router(analytics.router)
app.include_router(ai.router)
app.include_router(audit.router)

# Mount static files
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_db_ready = False

def ensure_db_ready():
    global _db_ready
    if not _db_ready:
        init_db()
        seed_all()
        _db_ready = True

@app.on_event("startup")
def on_startup():
    ensure_db_ready()

@app.middleware("http")
async def db_init_middleware(request, call_next):
    ensure_db_ready()
    return await call_next(request)

@app.get("/")
def serve_home():
    index_file = STATIC_DIR / "index.html"
    return FileResponse(str(index_file))

@app.get("/health")
def health_check():
    return {"status": "ok", "system": "AI School Procurement Management Platform", "version": "2.0.0"}
