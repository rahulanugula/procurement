import re
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from app.database import get_db_connection

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "dozen": 12, "twenty": 20,
    "fifty": 50, "hundred": 100
}

def parse_natural_language_request(text: str, user_department_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Parses a natural language Requirement (Goods or Services):
    - Determines if requirement is for Goods or a Service.
    - Extracts items and quantities.
    - Checks live Store inventory for stockable items.
    - Evaluates:
      1) Fully available in Store -> Issue from Store (no external procurement)
      2) Partially available -> Store Issue available qty + PR for shortage only!
      3) Out of stock / Service -> PR required
    - Suggests procurement routes (Direct, RFQ, Emergency, Existing Contract).
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    text_lower = text.lower()

    # 1. Fetch catalog items (both stockable goods and services)
    cursor.execute("""
        SELECT i.id, i.name, i.category, i.item_type, i.unit_of_measurement, i.min_stock_level,
               COALESCE(inv.available_quantity, 0) as available_quantity,
               COALESCE(inv.reserved_quantity, 0) as reserved_quantity,
               COALESCE(inv.location, 'Main Store') as location
        FROM items i
        LEFT JOIN inventory inv ON i.id = inv.item_id
    """)
    catalog_items = [dict(row) for row in cursor.fetchall()]

    # 2. Determine requirement type (Point 16: Goods vs Service)
    service_indicators = ["service", "servicing", "repair", "maintenance", "calibration", "printing", "consulting", "cleaning"]
    is_service = any(kw in text_lower for kw in service_indicators)
    req_type = "Service" if is_service else "Goods"

    # 3. Extract items/services and quantities
    extracted_items = []
    for item in catalog_items:
        item_name_lower = item["name"].lower()
        base_term = item_name_lower.rstrip('s')

        # Check for matching
        pattern = rf'(\b\d+\b|\b(?:{"|".join(NUMBER_WORDS.keys())})\b)?\s*(?:units?|pcs?|pieces?|boxes?|packs?|reams?|pairs?|rolls?)?\s*(?:of\s+)?(?:\b{re.escape(item_name_lower)}\b|\b{re.escape(base_term)}s?\b)'
        match = re.search(pattern, text_lower)

        if match or item_name_lower in text_lower or (len(base_term) > 3 and base_term in text_lower):
            qty = 1
            if match and match.group(1):
                qty_token = match.group(1).strip()
                if qty_token.isdigit():
                    qty = int(qty_token)
                elif qty_token in NUMBER_WORDS:
                    qty = NUMBER_WORDS[qty_token]
            else:
                num_match = re.search(rf'(\d+)\s*(?:units?|pcs?|pieces?|boxes?|packs?|reams?)?\s*(?:of\s+)?\w*\s*{re.escape(base_term)}', text_lower)
                if num_match:
                    qty = int(num_match.group(1))
                else:
                    general_num = re.search(r'\b(\d+)\b', text)
                    if general_num:
                        qty = int(general_num.group(1))

            extracted_items.append({
                "item_id": item["id"],
                "item_name": item["name"],
                "category": item["category"],
                "item_type": item["item_type"],
                "requested_quantity": qty,
                "unit": item["unit_of_measurement"],
                "min_stock_level": item["min_stock_level"],
                "available_quantity": item["available_quantity"],
                "location": item["location"]
            })

    # Fallback if no item matched
    if not extracted_items:
        general_qty_match = re.search(r'\b(\d+)\b', text)
        qty = int(general_qty_match.group(1)) if general_qty_match else 1
        extracted_items.append({
            "item_id": None,
            "item_name": "General Requirement",
            "category": "Uncategorized",
            "item_type": "SERVICE" if is_service else "STOCKABLE",
            "requested_quantity": qty,
            "unit": "Jobs" if is_service else "Units",
            "min_stock_level": 0,
            "available_quantity": 0,
            "location": "N/A"
        })

    # 4. Detect Department
    cursor.execute("SELECT id, name, code FROM departments")
    departments = [dict(row) for row in cursor.fetchall()]
    detected_department = None

    dept_keywords = {
        "IT": ["it", "information technology", "computer lab", "hardware", "cables", "hdmi", "laptop", "network", "ac maintenance"],
        "ACAD": ["academics", "classroom", "curriculum", "teaching", "exam", "grade", "markers"],
        "SCI": ["science", "lab", "laboratory", "physics", "chemistry", "biology", "microscope", "slides", "autoclave", "calibration"],
        "SPORT": ["sport", "sports", "football", "athletic", "gym", "coach", "ball", "match"],
        "ART": ["art", "event", "craft", "theater", "paint", "canvas", "banner", "stage"],
        "LIB": ["library", "book", "reading", "journal", "periodical"],
        "MAINT": ["maintenance", "repair", "facility", "facilities", "electric", "plumbing", "ac"],
        "ADMIN": ["admin", "administration", "principal", "office", "paper"]
    }

    for d in departments:
        code = d["code"]
        keywords = dept_keywords.get(code, [])
        for kw in keywords:
            if re.search(rf'\b{re.escape(kw)}\b', text_lower):
                detected_department = d
                break
        if detected_department:
            break

    if not detected_department and user_department_id:
        for d in departments:
            if d["id"] == user_department_id:
                detected_department = d
                break

    if not detected_department and departments:
        detected_department = departments[0]

    # 5. Detect Priority
    priority = "Medium"
    if any(k in text_lower for k in ["urgent", "immediately", "asap", "emergency", "critical"]):
        priority = "Urgent"
    elif any(k in text_lower for k in ["high priority", "soon", "needed quickly", "important"]):
        priority = "High"
    elif any(k in text_lower for k in ["low priority", "whenever", "next term", "no rush"]):
        priority = "Low"

    # 6. Delivery Date
    required_date = None
    date_match = re.search(r'\b(202\d-\d{2}-\d{2})\b', text)
    if date_match:
        required_date = date_match.group(1)
    else:
        days = 2 if priority == "Urgent" else (4 if priority == "High" else 7)
        required_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")

    # 7. Analyze stock and determine fulfillment strategy (Point 2, 4, 16)
    item_analysis_list = []
    overall_recommendations = []

    for it in extracted_items:
        req_qty = it["requested_quantity"]
        avail_qty = it["available_quantity"]
        itype = it["item_type"]

        if itype == "SERVICE":
            # Point 16: Services do not have stock movement
            strategy = "SERVICE_PROCUREMENT"
            store_issue_qty = 0
            procure_qty = req_qty
            desc = f"Service Requirement: No store stock exists for services. Issue Service PR and engage qualified service contractor."
            dest_type = "Service Completed"
        elif avail_qty >= req_qty:
            # Point 2: Fully available -> Issue from store -> Requirement fulfilled
            strategy = "STORE_ISSUE"
            store_issue_qty = req_qty
            procure_qty = 0
            desc = f"Store Fulfillment: Complete requirement ({req_qty} {it['unit']}) can be fulfilled immediately from warehouse store stock ({avail_qty} available). No external purchase needed."
            dest_type = "Direct to Department"
        elif avail_qty > 0:
            # Point 4: Partial fulfillment -> issue available X + procure only shortage Y
            strategy = "PARTIAL_FULFILLMENT"
            store_issue_qty = avail_qty
            procure_qty = req_qty - avail_qty
            desc = f"Partial Store Fulfilment: Issue all {avail_qty} available {it['unit']} from Store inventory. Generate Purchase Requisition for shortage of {procure_qty} {it['unit']} only."
            dest_type = "Store Stock"
        else:
            # Out of stock
            strategy = "EXTERNAL_PROCUREMENT"
            store_issue_qty = 0
            procure_qty = req_qty
            desc = f"External Procurement Required: Zero warehouse stock available. Create Purchase Requisition (PR) for {req_qty} {it['unit']}."
            dest_type = "Store Stock"

        # Candidate vendors
        candidate_vendors = []
        if it["item_id"]:
            cursor.execute("""
                SELECT v.id, v.vendor_name, v.company_name, v.vendor_rating,
                       vp.standard_price, vp.lead_time_days
                FROM vendors v
                JOIN vendor_products vp ON v.id = vp.vendor_id
                WHERE vp.item_id = ? AND v.status = 'Active'
                ORDER BY v.vendor_rating DESC, vp.standard_price ASC
            """, (it["item_id"],))
            candidate_vendors = [dict(row) for row in cursor.fetchall()]

        # Recommend procurement route (Point 6)
        suggested_route = "Standard RFQ"
        if priority == "Urgent":
            suggested_route = "Emergency Purchase"
        elif procure_qty > 0 and it.get("unit_price_estimate", 0) * procure_qty < 100:
            suggested_route = "Direct Purchase"

        item_analysis = {
            "item_id": it["item_id"],
            "item_name": it["item_name"],
            "category": it["category"],
            "item_type": itype,
            "requested_quantity": req_qty,
            "unit": it["unit"],
            "available_quantity": avail_qty,
            "strategy": strategy,
            "store_issue_quantity": store_issue_qty,
            "procure_quantity": procure_qty,
            "destination_type": dest_type,
            "suggested_route": suggested_route,
            "action_description": desc,
            "candidate_vendors": candidate_vendors
        }
        item_analysis_list.append(item_analysis)
        overall_recommendations.append(desc)

    conn.close()

    explanation = (
        f"Requirement Evaluation ({req_type}): Detected {len(extracted_items)} item/service request(s) for "
        f"{detected_department['name'] if detected_department else 'Department'}. "
        + " ".join(overall_recommendations) +
        " (Governing Principle: A requirement does not automatically mean a purchase. "
        "The system first checks store stock to fulfill all or part of the requirement locally.)"
    )

    return {
        "raw_text": text,
        "requirement_type": req_type,
        "priority": priority,
        "required_date": required_date,
        "department": detected_department,
        "items": item_analysis_list,
        "explanation": explanation,
        "timestamp": datetime.now().isoformat()
    }
