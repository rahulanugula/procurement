import unittest
import os
import sys
import uuid

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi import HTTPException
from app.seed_data import seed_all
from app.routers.auth import login
from app.routers.departments import list_departments, get_department, create_department, update_department
from app.routers.inventory import list_inventory, low_stock_alerts, create_item, update_stock
from app.routers.vendors import list_vendors, recommend_vendors_for_item
from app.routers.comments import add_comment, get_comments_for_request, moderate_comment
from app.routers.audit import list_audit_logs
from app.routers.requests import list_requests
from app.models.schemas import (
    LoginRequest, DepartmentCreate, DepartmentUpdate, ItemCreate, StockUpdate,
    CommentCreate, CommentModeration
)

class TestProcurementAPIModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_all()

    def get_user(self, username, password):
        res = login(LoginRequest(username=username, password=password))
        return res["user"]

    def test_auth_and_roles(self):
        admin = self.get_user("admin", "admin123")
        self.assertEqual(admin["role"], "Admin")

        head = self.get_user("it.head", "head123")
        self.assertEqual(head["role"], "Department Head")

        staff = self.get_user("it.teacher", "teacher123")
        self.assertEqual(staff["role"], "Department Staff")

        vendor = self.get_user("vendor.g", "vendor123")
        self.assertEqual(vendor["role"], "Vendor")

        with self.assertRaises(HTTPException):
            self.get_user("admin", "wrong_password")

    def test_department_management(self):
        admin = self.get_user("admin", "admin123")
        depts = list_departments(current_user=admin)
        self.assertGreaterEqual(len(depts), 8)
        dept_names = [d["name"] for d in depts]
        self.assertIn("Information Technology (IT)", dept_names)
        self.assertIn("Academics", dept_names)
        self.assertIn("Science Laboratory", dept_names)

        # Admin creates and updates department with unique name/code
        uid = uuid.uuid4().hex[:6].upper()
        new_d = create_department(DepartmentCreate(name=f"Robotics Club {uid}", code=f"RB{uid}", budget=5000.0), current_user=admin)
        self.assertIn("id", new_d)
        update_department(new_d["id"], DepartmentUpdate(budget=6500.0), current_user=admin)
        d_info = get_department(new_d["id"], current_user=admin)
        self.assertEqual(d_info["budget"], 6500.0)

    def test_inventory_and_low_stock(self):
        admin = self.get_user("admin", "admin123")
        items = list_inventory(current_user=admin)
        self.assertGreaterEqual(len(items), 7)

        # Check low stock alerts
        alerts = low_stock_alerts(current_user=admin)
        self.assertTrue(isinstance(alerts, list))

        # Admin adds and updates stock with unique item name
        uid = uuid.uuid4().hex[:4]
        new_it = create_item(ItemCreate(name=f"Microcontroller Kit {uid}", category="Electronics", min_stock_level=10, initial_stock=15), current_user=admin)
        update_stock(new_it["id"], StockUpdate(available_quantity=20), current_user=admin)

    def test_vendor_recommendations(self):
        admin = self.get_user("admin", "admin123")
        # HDMI Cable item ID is 4
        recs = recommend_vendors_for_item(4, current_user=admin)
        self.assertIn("recommendations", recs)
        self.assertGreaterEqual(len(recs["recommendations"]), 1)
        self.assertIn("disclaimer", recs)

    def test_controlled_comments_moderation(self):
        admin = self.get_user("admin", "admin123")
        vendor = self.get_user("vendor.g", "vendor123")
        staff = self.get_user("it.teacher", "teacher123")

        # Find or use an active request
        reqs = list_requests(current_user=admin)
        if not reqs:
            return
        req_id = reqs[0]["id"]

        # Vendor submits comment -> MUST be 'Pending Admin Moderation'
        v_comm = add_comment(CommentCreate(request_id=req_id, comment_text="We have expedited shipping available."), current_user=vendor)
        self.assertEqual(v_comm["status"], "Pending Admin Moderation")

        # Department staff should NOT see this pending vendor comment
        staff_comments = get_comments_for_request(req_id, current_user=staff)
        self.assertFalse(any(c["id"] == v_comm["comment_id"] for c in staff_comments))

        # Admin approves the comment
        moderate_comment(v_comm["comment_id"], CommentModeration(action="APPROVE"), current_user=admin)

        # Now department staff CAN see the approved vendor comment
        staff_comments_after = get_comments_for_request(req_id, current_user=staff)
        self.assertTrue(any(c["id"] == v_comm["comment_id"] for c in staff_comments_after))

    def test_audit_logs(self):
        admin = self.get_user("admin", "admin123")
        logs = list_audit_logs(limit=20, current_user=admin)
        self.assertGreater(len(logs), 0)
        self.assertTrue(any("action" in l for l in logs))

if __name__ == "__main__":
    unittest.main()
