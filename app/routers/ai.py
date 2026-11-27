from fastapi import APIRouter, HTTPException, status, Depends
from app.models.schemas import AIAnalyzeRequest
from app.services.ai_service import parse_natural_language_request
from app.services.jwt_auth import get_current_user

router = APIRouter(prefix="/api/ai", tags=["AI Procurement Intelligence"])

@router.post("/analyze-request")
def analyze_request(payload: AIAnalyzeRequest, current_user: dict = Depends(get_current_user)):
    """
    NLP Entity & Request Intelligence:
    - Extracts items and quantities
    - Identifies department and urgency
    - Checks real-time warehouse inventory
    - Detects duplicate/similar open requests
    - Recommends stock fulfillment vs vendor RFQ
    - Suggests qualified vendor candidates
    - Emits human-readable explanation
    """
    dept_id = payload.department_id or current_user.get("department_id")
    result = parse_natural_language_request(payload.text, dept_id)
    return result
