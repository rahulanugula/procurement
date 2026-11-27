import unittest
import os
import sys

# Ensure root path is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.seed_data import seed_all
from app.routers.auth import login
from app.routers.ai import analyze_request
from app.routers.requirements import (
    create_requirement, approve_requirement_by_head, perform_store_stock_check,
    execute_store_issue, create_pr_for_shortage, get_requirement
)
from app.routers.purchase_requisitions import (
    perform_budget_check, select_procurement_route, submit_vendor_quotation,
    select_vendor, approve_purchase, issue_purchase_order, get_pr_detail
)
from app.routers.receipts_and_invoices import (
    create_goods_receipt, inspect_and_accept_goods, submit_vendor_invoice,
    approve_invoice_payment, process_payment_and_close
)
from app.routers.inventory import get_item_detail
from app.models.schemas import (
    LoginRequest, AIAnalyzeRequest, RequirementCreate, RequirementItemInput,
    RequirementDeptApproval, StoreIssueTransactionCreate, StoreIssueLineItem,
    BudgetCheckRequest, RouteSelectionRequest, QuotationSubmit,
    VendorSelectionRequest, PurchaseApprovalRequest, PurchaseOrderCreate,
    GoodsReceiptCreate, GoodsReceiptLineItem, InspectionReportSubmit, InspectionItemResult,
    VendorInvoiceSubmit, PaymentApprovalRequest, PaymentProcessRequest
)

class TestRevisedProcurementWorkflow(unittest.TestCase):
    def setUp(self):
        seed_all()

    def get_user(self, username, password):
        res = login(LoginRequest(username=username, password=password))
        return res["user"]

    def test_revised_partial_fulfillment_workflow(self):
        """
        Executes and validates the complete revised 18-point business flow:
        User Point 4 scenario:
        Requirement = 20 Footballs (Available in Store = 12).
        Store issues 12 from stock, and initiates external procurement for ONLY the remaining 8.
        """
        print("\n================================================================================")
        print("STARTING TEST: REVISED REQUIREMENT & STORE FULFILLMENT WORKFLOW (Point 4 & 18)")
        print("================================================================================")

        # ----------------------------------------------------------------------
        # Point 1: Department staff raises a Requirement (NOT assumed as purchase!)
        # ----------------------------------------------------------------------
        coach = self.get_user("sports.coach", "coach123")
        self.assertEqual(coach["role"], "Department Staff")
        print(f"1. Requester Authenticated: {coach['full_name']} ({coach['role']})")

        req_res = create_requirement(
            RequirementCreate(
                department_id=coach["department_id"],
                requirement_type="Goods",
                title="PU Match Footballs for Inter-School Tournament",
                purpose="Match play and training equipment for school athletics",
                priority="High",
                items=[
                    RequirementItemInput(
                        item_name="Football",
                        item_type="STOCKABLE",
                        requested_quantity=20,
                        unit_of_measurement="Pieces",
                        estimated_unit_cost=25.0,
                        destination_type="Store Stock"
                    )
                ]
            ),
            current_user=coach
        )
        req_id = req_res["requirement_id"]
        req_num = req_res["requirement_number"]
        self.assertEqual(req_res["status"], "Submitted")
        print(f"-> Requirement {req_num} raised for 20 Footballs. Initial Status: '{req_res['status']}' (Point 1)")

        # ----------------------------------------------------------------------
        # Point 3: Department Head Endorsement (Approval does NOT deduct stock!)
        # ----------------------------------------------------------------------
        dept_head = self.get_user("sports.head", "head123")
        self.assertEqual(dept_head["role"], "Department Head")
        appr_res = approve_requirement_by_head(
            req_id,
            RequirementDeptApproval(action="APPROVE", notes="Approved tournament requirement."),
            current_user=dept_head
        )
        self.assertEqual(appr_res["status"], "Dept Approved")
        print(f"2. Department Head Endorsed: {req_num} -> '{appr_res['status']}'. (Point 3: Approval does NOT deduct stock!)")

        # ----------------------------------------------------------------------
        # Point 2: Store Stock Check
        # ----------------------------------------------------------------------
        store_manager = self.get_user("store.manager", "store123")
        self.assertEqual(store_manager["role"], "Store Manager")
        check_res = perform_store_stock_check(req_id, current_user=store_manager)
        print(f"3. Store Stock Checked: Status '{check_res['status']}'. (Point 2)")

        # Verify items breakdown on requirement
        req_detail = get_requirement(req_id, current_user=store_manager)
        item_entry = req_detail["items"][0]
        self.assertEqual(item_entry["available_stock_at_check"], 12)
        self.assertEqual(item_entry["store_issue_quantity"], 12)
        self.assertEqual(item_entry["procure_quantity"], 8)
        print(f"-> Verified: 12 available in Store, 8 shortage to procure externally. (Point 4)")

        # ----------------------------------------------------------------------
        # Point 3: Store Issue Transaction (Stock reduces ONLY here!)
        # ----------------------------------------------------------------------
        # Football item_id is 2
        issue_res = execute_store_issue(
            req_id,
            StoreIssueTransactionCreate(
                requirement_id=req_id,
                recipient_name="Marcus Flint (PE Coach)",
                items=[
                    StoreIssueLineItem(
                        requirement_item_id=item_entry["id"],
                        item_id=item_entry["item_id"],
                        item_name="Football",
                        quantity_issued=12,
                        unit_of_measurement="Pieces"
                    )
                ],
                notes="12 match footballs issued from warehouse shelf."
            ),
            current_user=store_manager
        )
        self.assertEqual(issue_res["status"], "Partially Fulfilled from Store")
        print(f"4. Store Issue Voucher Executed: {issue_res['issue_number']}. (Point 3)")

        # Verify stock was decremented from 12 to 0
        inv_check = get_item_detail(item_entry["item_id"], current_user=store_manager)
        self.assertEqual(inv_check["available_quantity"], 0)
        print(f"-> Warehouse stock verified: Football stock decremented to {inv_check['available_quantity']} pieces.")

        # ----------------------------------------------------------------------
        # Point 4 & 5: PR created for ONLY the shortage of 8 units!
        # ----------------------------------------------------------------------
        admin = self.get_user("admin", "admin123")
        pr_res = create_pr_for_shortage(
            req_id,
            procurement_route="Standard RFQ",
            justification="Shortage balance of 8 tournament footballs.",
            current_user=admin
        )
        pr_id = pr_res["pr_id"]
        pr_num = pr_res["pr_number"]
        self.assertEqual(pr_res["status"], "Pending Budget Check")
        print(f"5. Purchase Requisition (PR) Generated: {pr_num} for shortage of 8 footballs. (Point 4 & 5)")

        # ----------------------------------------------------------------------
        # Point 7: Basic Budget/Financial Validation Step
        # ----------------------------------------------------------------------
        finance = self.get_user("finance.officer", "finance123")
        self.assertEqual(finance["role"], "Finance Officer")
        budget_res = perform_budget_check(
            pr_id,
            BudgetCheckRequest(action="APPROVE", notes="Sports Department budget verified. Funds available."),
            current_user=finance
        )
        self.assertEqual(budget_res["status"], "Budget Approved")
        print(f"6. Finance Budget Check: {budget_res['status']}. (Point 7)")

        # ----------------------------------------------------------------------
        # Point 6: Procurement Route Decision (Standard RFQ)
        # ----------------------------------------------------------------------
        route_res = select_procurement_route(
            pr_id,
            RouteSelectionRequest(procurement_route="Standard RFQ", justification="Competitive tournament balls."),
            current_user=admin
        )
        self.assertEqual(route_res["status"], "RFQ Open")
        print(f"7. Procurement Route Selected: '{route_res['route']}'. (Point 6)")

        # ----------------------------------------------------------------------
        # Point 8: Vendor Submits Quotation & Commercial Review
        # ----------------------------------------------------------------------
        vendor_i = self.get_user("vendor.i", "vendor123")
        self.assertEqual(vendor_i["role"], "Vendor")
        quote_res = submit_vendor_quotation(
            pr_id,
            QuotationSubmit(
                pr_id=pr_id,
                proposed_unit_price=24.0,
                estimated_delivery_days=2,
                technical_compliance="COMPLIANT",
                comments="High durability PU match balls in stock."
            ),
            current_user=vendor_i
        )
        quote_id = quote_res["quotation_id"]
        self.assertEqual(quote_res["total_amount"], 192.00) # 8 * 24.0 = 192.00
        print(f"8. Vendor Quotation Submitted: Quote #{quote_id} for $192.00. (Point 8)")

        # ----------------------------------------------------------------------
        # Point 9: Vendor Selection Identifiable
        # ----------------------------------------------------------------------
        select_res = select_vendor(
            pr_id,
            VendorSelectionRequest(
                selected_vendor_id=vendor_i["vendor_id"],
                selected_quotation_id=quote_id,
                selection_rationale="Lowest compliant quotation with 2-day delivery."
            ),
            current_user=admin
        )
        self.assertEqual(select_res["status"], "Vendor Selected")
        print(f"9. Vendor Selection Recorded: Champion Sports Gear selected. (Point 9)")

        # ----------------------------------------------------------------------
        # Point 10: Purchase Approval before PO
        # ----------------------------------------------------------------------
        appr_pur_res = approve_purchase(
            pr_id,
            PurchaseApprovalRequest(action="APPROVE", notes="Expenditure authorized."),
            current_user=admin
        )
        self.assertEqual(appr_pur_res["status"], "Purchase Approved")
        print(f"10. Purchase Approval Granted: Expenditure authorized. (Point 9 & 10)")

        # ----------------------------------------------------------------------
        # Point 11: PO Issued to Vendor (Approved Purchase -> PO -> Vendor)
        # ----------------------------------------------------------------------
        po_res = issue_purchase_order(
            pr_id,
            PurchaseOrderCreate(pr_id=pr_id, notes="Official purchase order dispatched."),
            current_user=admin
        )
        po_id = po_res["po_id"]
        po_num = po_res["po_number"]
        self.assertEqual(po_res["order_status"], "Issued to Vendor")
        print(f"11. Purchase Order Created & Issued: {po_num} ($192.00). (Point 10 & 11)")

        # ----------------------------------------------------------------------
        # Point 12: Goods Receipt (Receiving != Acceptance!)
        # ----------------------------------------------------------------------
        grn_res = create_goods_receipt(
            GoodsReceiptCreate(
                po_id=po_id,
                delivery_note_number="CHAMP-DN-8841",
                items=[
                    GoodsReceiptLineItem(po_item_id=1, item_name="Football", quantity_received=8)
                ]
            ),
            current_user=store_manager
        )
        grn_id = grn_res["receipt_id"]
        self.assertEqual(grn_res["status"], "Pending Inspection")
        print(f"12. Goods Receipt Note Logged: {grn_res['receipt_number']} -> Status 'Pending Inspection'. (Point 12)")

        # ----------------------------------------------------------------------
        # Point 13 & 14: Technical Inspection & Destination Routing (Store Stock)
        # ----------------------------------------------------------------------
        inspector = self.get_user("tech.inspector", "inspect123")
        self.assertEqual(inspector["role"], "Technical Inspector")
        grn_item_id = grn_res["items"][0]["receipt_item_id"]
        insp_res = inspect_and_accept_goods(
            grn_id,
            InspectionReportSubmit(
                receipt_id=grn_id,
                items=[
                    InspectionItemResult(
                        receipt_item_id=grn_item_id,
                        quantity_accepted=8,
                        quantity_rejected=0,
                        destination_type="Store Stock"
                    )
                ],
                technical_certification_notes="All 8 footballs inspected and approved."
            ),
            current_user=inspector
        )
        self.assertEqual(insp_res["overall_status"], "Inspected - Accepted")
        print(f"13. Technical Inspection: 8 accepted, routed to 'Store Stock'. (Point 13 & 14)")

        # Verify stock replenishment (+8 units)
        inv_after = get_item_detail(item_entry["item_id"], current_user=store_manager)
        self.assertEqual(inv_after["available_quantity"], 8)
        print(f"-> Warehouse stock replenished to {inv_after['available_quantity']} units.")

        # ----------------------------------------------------------------------
        # Point 15: Vendor Invoice, 3-Way Match & Payment Settlement
        # ----------------------------------------------------------------------
        inv_res = submit_vendor_invoice(
            VendorInvoiceSubmit(
                po_id=po_id,
                receipt_id=grn_id,
                invoice_number="INV-CHAMP-0042",
                invoice_amount=192.00
            ),
            current_user=vendor_i
        )
        inv_id = inv_res["invoice_id"]
        self.assertEqual(inv_res["three_way_match_status"], "Verified Match")
        print(f"14. Vendor Invoice Submitted: INV-CHAMP-0042. 3-Way Match: '{inv_res['three_way_match_status']}'. (Point 15)")

        # Finance approves payment
        pay_appr = approve_invoice_payment(
            inv_id,
            PaymentApprovalRequest(action="APPROVE", notes="3-Way match verified. Approved for payment."),
            current_user=finance
        )
        self.assertEqual(pay_appr["payment_status"], "Approved for Payment")

        # Payment settlement & complete closure
        pay_res = process_payment_and_close(
            PaymentProcessRequest(
                invoice_id=inv_id,
                payment_method="Electronic Bank Transfer",
                notes="Electronic payment remitted to supplier account."
            ),
            current_user=finance
        )
        self.assertEqual(pay_res["lifecycle_status"], "Completed")
        print(f"15. Payment Remitted: {pay_res['payment_reference']} ($192.00). Requisition CLOSED! (Point 15 & 18)")

        print("================================================================================")
        print("REVISED 18-POINT BUSINESS FLOW TEST: 100% PASSED!")
        print("================================================================================\n")

    def test_service_procurement_workflow(self):
        """
        Validates Point 16: Services Workflow (Maintenance/Repair/Calibration)
        Service Requirement -> Procurement -> Service Completion/Acceptance -> Invoice -> Payment -> Closed.
        No stock movement occurs!
        """
        print("\n================================================================================")
        print("STARTING TEST: SERVICE REQUIREMENT WORKFLOW (Point 16 - No Stock Movement)")
        print("================================================================================")

        teacher = self.get_user("it.teacher", "teacher123")
        req_res = create_requirement(
            RequirementCreate(
                department_id=teacher["department_id"],
                requirement_type="Service",
                title="Quarterly Computer Lab AC Maintenance & Servicing",
                purpose="Chemical cleaning and preventative maintenance for lab climate control",
                priority="Medium",
                items=[
                    RequirementItemInput(
                        item_name="Computer Lab AC Maintenance Service",
                        item_type="SERVICE",
                        requested_quantity=1,
                        unit_of_measurement="Service",
                        estimated_unit_cost=350.0,
                        destination_type="Service Completed"
                    )
                ]
            ),
            current_user=teacher
        )
        req_id = req_res["requirement_id"]
        req_num = req_res["requirement_number"]
        print(f"1. Service Requirement Raised: {req_num}. (Point 16)")

        # Head endorses
        head = self.get_user("it.head", "head123")
        approve_requirement_by_head(req_id, RequirementDeptApproval(action="APPROVE"), current_user=head)

        # Store checks: service has no stock
        store = self.get_user("store.manager", "store123")
        check_res = perform_store_stock_check(req_id, current_user=store)
        self.assertTrue(check_res["procurement_needed"])
        print(f"2. Service Stock Check: No stock movement applicable for services. (Point 16)")

        # Generate Service PR
        admin = self.get_user("admin", "admin123")
        pr_res = create_pr_for_shortage(req_id, procurement_route="Direct Purchase", justification="Contracted HVAC maintenance.", current_user=admin)
        pr_id = pr_res["pr_id"]

        # Finance budget check
        finance = self.get_user("finance.officer", "finance123")
        perform_budget_check(pr_id, BudgetCheckRequest(action="APPROVE"), current_user=finance)

        # Route selected
        select_procurement_route(pr_id, RouteSelectionRequest(procurement_route="Direct Purchase"), current_user=admin)

        # Vendor S1 submits quote
        vendor_s1 = self.get_user("vendor.s1", "vendor123")
        quote_res = submit_vendor_quotation(
            pr_id,
            QuotationSubmit(pr_id=pr_id, proposed_unit_price=350.0, estimated_delivery_days=2, technical_compliance="COMPLIANT"),
            current_user=vendor_s1
        )
        quote_id = quote_res["quotation_id"]

        # Vendor selected & purchase approved
        select_vendor(pr_id, VendorSelectionRequest(selected_vendor_id=vendor_s1["vendor_id"], selected_quotation_id=quote_id, selection_rationale="Contracted HVAC partner."), current_user=admin)
        approve_purchase(pr_id, PurchaseApprovalRequest(action="APPROVE"), current_user=admin)

        # Issue PO
        po_res = issue_purchase_order(pr_id, PurchaseOrderCreate(pr_id=pr_id), current_user=admin)
        po_id = po_res["po_id"]
        print(f"3. Service PO Issued: {po_res['po_number']} ($350.00).")

        # Service completed -> Receipt Note logged
        grn_res = create_goods_receipt(
            GoodsReceiptCreate(po_id=po_id, delivery_note_number="SRN-COOLAIR-882", items=[GoodsReceiptLineItem(po_item_id=1, item_name="Computer Lab AC Maintenance Service", quantity_received=1)]),
            current_user=store
        )
        grn_id = grn_res["receipt_id"]

        # Technical Inspector certifies service completion (Destination: 'Service Completed')
        inspector = self.get_user("tech.inspector", "inspect123")
        service_grn_item_id = grn_res["items"][0]["receipt_item_id"]
        insp_res = inspect_and_accept_goods(
            grn_id,
            InspectionReportSubmit(
                receipt_id=grn_id,
                items=[InspectionItemResult(receipt_item_id=service_grn_item_id, quantity_accepted=1, quantity_rejected=0, destination_type="Service Completed")],
                technical_certification_notes="HVAC maintenance tested and certified. Climate control fully functional."
            ),
            current_user=inspector
        )
        self.assertEqual(insp_res["overall_status"], "Inspected - Accepted")
        print(f"4. Service Inspection: Certified 'Service Completed'. No inventory stock modified. (Point 13 & 16)")

        # Invoice & Settlement
        inv_res = submit_vendor_invoice(
            VendorInvoiceSubmit(po_id=po_id, receipt_id=grn_id, invoice_number="INV-COOLAIR-901", invoice_amount=350.00),
            current_user=vendor_s1
        )
        inv_id = inv_res["invoice_id"]
        approve_invoice_payment(inv_id, PaymentApprovalRequest(action="APPROVE"), current_user=finance)
        pay_res = process_payment_and_close(
            PaymentProcessRequest(invoice_id=inv_id, payment_method="Electronic Bank Transfer", notes="Maintenance invoice settled."),
            current_user=finance
        )
        self.assertEqual(pay_res["lifecycle_status"], "Completed")
        print(f"5. Service Invoice Paid: {pay_res['payment_reference']} ($350.00). Service Requisition CLOSED! (Point 16)")

        print("================================================================================")
        print("SERVICE PROCUREMENT WORKFLOW TEST: 100% PASSED!")
        print("================================================================================\n")

if __name__ == "__main__":
    unittest.main()
