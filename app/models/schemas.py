from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

# Authentication
class LoginRequest(BaseModel):
    username: str
    password: str

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    vendor_id: Optional[int] = None
    vendor_name: Optional[str] = None

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

# Departments
class DepartmentCreate(BaseModel):
    name: str
    code: str
    budget: float = 0.0
    description: Optional[str] = None
    head_user_id: Optional[int] = None

class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    budget: Optional[float] = None
    description: Optional[str] = None
    head_user_id: Optional[int] = None

# Inventory Items
class ItemCreate(BaseModel):
    name: str
    category: str
    item_type: str = "STOCKABLE" # 'STOCKABLE', 'NON_STOCKABLE', 'SERVICE'
    description: Optional[str] = None
    unit_of_measurement: str = "Units"
    min_stock_level: int = 5
    initial_stock: int = 0
    location: Optional[str] = "Main Store"
    associated_vendor_ids: Optional[List[int]] = []

class ItemUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    item_type: Optional[str] = None
    description: Optional[str] = None
    unit_of_measurement: Optional[str] = None
    min_stock_level: Optional[int] = None
    location: Optional[str] = None
    associated_vendor_ids: Optional[List[int]] = None

class StockUpdate(BaseModel):
    available_quantity: int
    location: Optional[str] = None
    reason: Optional[str] = "Manual warehouse count adjustment"

# Vendors
class VendorCreate(BaseModel):
    vendor_name: str
    company_name: str
    contact_person: str
    email: str
    phone: Optional[str] = None
    address: Optional[str] = None
    products_supplied: Optional[str] = None
    product_category: Optional[str] = None
    quoted_price: Optional[float] = 0.0
    delivery_time: Optional[str] = "2-4 days"
    vendor_rating: Optional[float] = 4.5
    status: Optional[str] = "Active"
    item_ids: Optional[List[int]] = []

class VendorUpdate(BaseModel):
    vendor_name: Optional[str] = None
    company_name: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    products_supplied: Optional[str] = None
    product_category: Optional[str] = None
    quoted_price: Optional[float] = None
    delivery_time: Optional[str] = None
    vendor_rating: Optional[float] = None
    status: Optional[str] = None
    item_ids: Optional[List[int]] = None

# -------------------------------------------------------------
# 1. REQUIREMENTS (Point 1: What is needed - Goods or Services)
# -------------------------------------------------------------
class RequirementItemInput(BaseModel):
    item_id: Optional[int] = None
    item_name: str
    category: Optional[str] = "General"
    item_type: Optional[str] = "STOCKABLE" # 'STOCKABLE', 'NON_STOCKABLE', 'SERVICE'
    requested_quantity: int = Field(gt=0)
    unit_of_measurement: Optional[str] = "Units"
    estimated_unit_cost: Optional[float] = 0.0
    description: Optional[str] = None
    destination_type: Optional[str] = "Store Stock"

class RequirementCreate(BaseModel):
    department_id: Optional[int] = None
    requirement_type: str = "Goods" # 'Goods' or 'Service'
    title: str
    purpose: str
    priority: str = "Medium"
    required_date: Optional[str] = None
    items: List[RequirementItemInput]
    raw_ai_text: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None

class RequirementDeptApproval(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    notes: Optional[str] = "Requirement reviewed and endorsed by Department Head."

# -------------------------------------------------------------
# 2. STOCK CHECK & STORE ISSUE (Point 2, 3, 4: Store Issue transaction)
# -------------------------------------------------------------
class StoreIssueLineItem(BaseModel):
    requirement_item_id: Optional[int] = None
    item_id: int
    item_name: str
    quantity_issued: int = Field(gt=0)
    unit_of_measurement: Optional[str] = "Units"

class StoreIssueTransactionCreate(BaseModel):
    requirement_id: int
    recipient_name: str
    items: List[StoreIssueLineItem]
    notes: Optional[str] = "Store issue voucher executed from warehouse inventory."

# -------------------------------------------------------------
# 3. PURCHASE REQUISITIONS & BUDGET CHECK (Point 5, 6, 7)
# -------------------------------------------------------------
class PRItemInput(BaseModel):
    requirement_item_id: Optional[int] = None
    item_name: str
    category: Optional[str] = "General"
    item_type: Optional[str] = "STOCKABLE"
    quantity: int = Field(gt=0)
    unit_of_measurement: Optional[str] = "Units"
    estimated_unit_price: float = Field(default=0.0, ge=0.0)
    destination_type: Optional[str] = "Store Stock"
    notes: Optional[str] = None

class PurchaseRequisitionCreate(BaseModel):
    requirement_id: Optional[int] = None
    department_id: int
    title: str
    justification: str
    procurement_route: str = "Standard RFQ" # 'Direct Purchase', 'Standard RFQ', 'Emergency Purchase', 'Existing Contract'
    items: List[PRItemInput]

class BudgetCheckRequest(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    notes: Optional[str] = "Budget validated against annual departmental funds."

class RouteSelectionRequest(BaseModel):
    procurement_route: str # 'Direct Purchase', 'Standard RFQ', 'Emergency Purchase', 'Existing Contract'
    justification: Optional[str] = "Route chosen based on value and urgency guidelines."

# -------------------------------------------------------------
# 4. QUOTATIONS & VENDOR SELECTION (Point 8 & 9)
# -------------------------------------------------------------
class QuotationSubmit(BaseModel):
    pr_id: Optional[int] = None
    request_id: Optional[int] = None
    proposed_unit_price: float = Field(gt=0)
    estimated_delivery_days: int = Field(gt=0)
    technical_compliance: Optional[str] = "COMPLIANT"
    comments: Optional[str] = None
    document_url: Optional[str] = None

class QuotationModeration(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    admin_reason: Optional[str] = None

class CommercialEvaluationRequest(BaseModel):
    quotation_id: int
    status: str # 'Recommended', 'Rejected'
    review_notes: str

class VendorSelectionRequest(BaseModel):
    selected_vendor_id: int
    selected_quotation_id: int
    selection_rationale: str

class PurchaseApprovalRequest(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    notes: Optional[str] = "Purchase expenditure authorized prior to PO issuance."

# -------------------------------------------------------------
# 5. PURCHASE ORDERS (Point 10 & 11: Approved Purchase -> PO -> Vendor)
# -------------------------------------------------------------
class PurchaseOrderCreate(BaseModel):
    pr_id: int
    notes: Optional[str] = "Official Purchase Order dispatched to supplier."

class POStatusUpdate(BaseModel):
    order_status: str # 'Vendor Accepted', 'In Fulfillment', 'Delivered', 'Cancelled'
    notes: Optional[str] = None

# -------------------------------------------------------------
# 6. GOODS RECEIPT, INSPECTION & ROUTING (Point 12, 13, 14)
# -------------------------------------------------------------
class GoodsReceiptLineItem(BaseModel):
    po_item_id: int
    item_name: str
    quantity_received: int = Field(gt=0)
    delivery_note_ref: Optional[str] = None

class GoodsReceiptCreate(BaseModel):
    po_id: int
    delivery_note_number: Optional[str] = None
    carrier_tracking: Optional[str] = None
    items: List[GoodsReceiptLineItem]

class InspectionItemResult(BaseModel):
    receipt_item_id: int
    quantity_accepted: int = Field(ge=0)
    quantity_rejected: int = Field(default=0, ge=0)
    rejection_reason: Optional[str] = None
    destination_type: str = "Store Stock" # 'Store Stock', 'Direct to Department', 'Asset Register', 'Service Completed'
    notes: Optional[str] = None

class InspectionReportSubmit(BaseModel):
    receipt_id: int
    items: List[InspectionItemResult]
    technical_certification_notes: Optional[str] = "Goods inspected against purchase specifications."

# -------------------------------------------------------------
# 7. INVOICING & PAYMENT (Point 15)
# -------------------------------------------------------------
class VendorInvoiceSubmit(BaseModel):
    po_id: int
    receipt_id: Optional[int] = None
    invoice_number: str
    invoice_amount: float = Field(gt=0)
    invoice_date: Optional[str] = None

class PaymentApprovalRequest(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    notes: Optional[str] = "3-Way matching verified against PO and Goods Receipt. Approved for payment."

class PaymentProcessRequest(BaseModel):
    invoice_id: int
    payment_method: str = "Electronic Bank Transfer" # 'Electronic Bank Transfer', 'School Check', 'Direct Debit'
    notes: Optional[str] = "Payment released and requisition closed."

# Comments & AI Analysis
class CommentCreate(BaseModel):
    entity_type: str = "Requirement" # 'Requirement', 'PR', 'PO'
    entity_id: int
    comment_text: str

class CommentModeration(BaseModel):
    action: str # 'APPROVE' or 'REJECT'
    admin_reason: Optional[str] = None

class AIAnalyzeRequest(BaseModel):
    text: str
    department_id: Optional[int] = None

# Legacy compatibility schemas
class ProcurementRequestCreate(BaseModel):
    department_id: Optional[int] = None
    purpose: str
    priority: str = "Medium"
    required_delivery_date: Optional[str] = None
    items: List[Any]
    raw_ai_text: Optional[str] = None
    ai_analysis: Optional[Dict[str, Any]] = None

class ItemApprovalSpec(BaseModel):
    item_id: Optional[int] = None
    item_name: str
    approved_quantity: int
    procure_quantity: int
    stock_deduct_quantity: int = 0

class AdminApprovalRequest(BaseModel):
    action: str
    notes: Optional[str] = ""
    assigned_vendor_id: Optional[int] = None
    item_approvals: Optional[List[ItemApprovalSpec]] = None

class FinalPurchaseApproval(BaseModel):
    quotation_id: Optional[int] = None
    notes: Optional[str] = "Final purchase authorized."

class OrderStatusUpdate(BaseModel):
    order_status: str
    notes: Optional[str] = None
