from datetime import datetime
from app.database import get_db_connection, init_db
from app.services.auth_service import hash_password

def seed_all():
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    # 1. Seed Roles (Point 17: conceptually distinguish roles)
    roles = [
        ("Admin", "Chief Administrator / Superuser overseeing school operations"),
        ("Department Head", "Approver for departmental requirements"),
        ("Department Staff", "Requester who raises requirements for items/services"),
        ("Store Manager", "Warehouse & Store Officer managing stock checks, store issues, and initial goods receipt"),
        ("Finance Officer", "Accounts & Finance Officer performing budget checks, invoice 3-way matching, and payment approvals"),
        ("Technical Inspector", "Specialist inspecting received goods or certifying completed services before acceptance"),
        ("Vendor", "External supplier receiving POs, submitting quotes/invoices, and delivering goods/services")
    ]
    for r_name, r_desc in roles:
        cursor.execute("INSERT OR IGNORE INTO roles (name, description) VALUES (?, ?)", (r_name, r_desc))

    # 2. Seed Departments
    departments = [
        ("Information Technology (IT)", "IT", 25000.0, "Campus computing, network infrastructure, and labs"),
        ("Academics", "ACAD", 18000.0, "Curriculum delivery, classrooms, and teaching resources"),
        ("Administration", "ADMIN", 30000.0, "School operations, general administrative and office supplies"),
        ("Library", "LIB", 12000.0, "Books, periodicals, digital archives, and media"),
        ("Sports", "SPORT", 15000.0, "Athletics, physical education, team sports and gym"),
        ("Science Laboratory", "SCI", 22000.0, "Physics, Chemistry, and Biology laboratory equipment and consumables"),
        ("Art and Events", "ART", 10000.0, "Art studio supplies, stage productions, and school events"),
        ("Maintenance and Facilities", "MAINT", 20000.0, "Campus upkeep, electrical, plumbing, and structural maintenance")
    ]
    for d_name, d_code, d_budget, d_desc in departments:
        cursor.execute("""
            INSERT OR IGNORE INTO departments (name, code, budget, description, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (d_name, d_code, d_budget, d_desc, now_str))

    cursor.execute("SELECT id, code FROM departments")
    dept_map = {row["code"]: row["id"] for row in cursor.fetchall()}

    # 3. Seed Items (Point 1 & 16: Goods vs Services, Stockable vs Non-stockable)
    items = [
        # Stockable Goods
        ("HDMI Cable", "IT Accessories", "STOCKABLE", "High-speed 2.0 4K 2-meter gold-plated HDMI cable", "Units", 5),
        ("Football", "Sports Gear", "STOCKABLE", "FIFA-standard size 5 PU match football", "Pieces", 5),
        ("Laptop", "Electronics", "STOCKABLE", "Core i5, 16GB RAM, 512GB SSD school laptop", "Units", 3),
        ("Colour Printer", "Electronics", "STOCKABLE", "Multifunction colour laser network printer", "Units", 2),
        ("Whiteboard Markers", "Stationery", "STOCKABLE", "Non-toxic assorted colors dry erase markers pack of 4", "Boxes", 20),
        ("Microscope Slides", "Science Lab", "STOCKABLE", "Pre-cleaned glass microscope blank slides box of 50", "Boxes", 10),
        ("A4 Printing Paper", "Stationery", "STOCKABLE", "75 GSM bright white printing reams 500 sheets", "Reams", 30),
        
        # Capital Assets / Direct Dept Deliveries
        ("Projector Screen 100-inch", "Electronics", "NON_STOCKABLE", "100-inch motorized wall-mount projection screen", "Units", 1),
        ("Smart Interactive Display 75-inch", "Electronics", "NON_STOCKABLE", "4K Ultra-HD 75-inch interactive touchscreen whiteboard", "Units", 1),
        
        # Services (Point 16: No stock movement!)
        ("Computer Lab AC Maintenance Service", "Maintenance", "SERVICE", "Quarterly chemical cleaning, gas top-up, and servicing for 4 AC units", "Service", 0),
        ("Science Lab Autoclave Calibration Service", "Calibration", "SERVICE", "Certified annual calibration and pressure vessel testing", "Service", 0),
        ("Annual Sports Day Stage & Banner Printing", "Printing", "SERVICE", "Custom large format vinyl backdrop banner and directional signage", "Job", 0)
    ]

    for item_name, cat, itype, desc, unit, min_stock in items:
        cursor.execute("""
            INSERT OR IGNORE INTO items (name, category, item_type, description, unit_of_measurement, min_stock_level, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (item_name, cat, itype, desc, unit, min_stock, now_str))

    cursor.execute("SELECT id, name FROM items")
    item_map = {row["name"]: row["id"] for row in cursor.fetchall()}

    # 4. Seed Inventory Quantities
    # HDMI Cable: Exactly 4 available (Point 17 scenario: 5 requested -> 4 from store, 1 procure)
    # Football: Exactly 12 available (Point 4 scenario: 20 requested -> 12 from store, 8 procure!)
    # Laptop: 5 available
    # Colour Printer: 2 available
    # Whiteboard Markers: 50 available
    inventory_initial = {
        "HDMI Cable": (4, 0, "IT Central Store - Shelf B2"),
        "Football": (12, 0, "Sports Equipment Room - Rack 1"),
        "Laptop": (5, 0, "IT Central Store - Secure Cabinet"),
        "Colour Printer": (2, 0, "IT Central Store - Shelf A1"),
        "Whiteboard Markers": (50, 0, "General Stationery Room"),
        "Microscope Slides": (15, 0, "Science Lab Prep Room"),
        "A4 Printing Paper": (45, 0, "Admin Copy Room")
    }

    for item_name, (avail, reserved, loc) in inventory_initial.items():
        if item_name in item_map:
            item_id = item_map[item_name]
            cursor.execute("""
                INSERT INTO inventory (item_id, available_quantity, reserved_quantity, location, last_updated)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(item_id) DO UPDATE SET
                    available_quantity = excluded.available_quantity,
                    reserved_quantity = excluded.reserved_quantity,
                    location = excluded.location,
                    last_updated = excluded.last_updated
            """, (item_id, avail, reserved, loc, now_str))

    # 5. Seed Vendors
    vendors = [
        # Laptop Vendors
        ("Vendor A", "Vendor A - Laptop World", "Alice Walker", "vendor.a@laptopworld.com", "+1-555-0101", "101 Silicon Valley Blvd", "Laptop, Laptops, Notebooks", "Electronics", 650.0, "2-4 days", 4.8),
        ("Vendor B", "Vendor B - Apex Computech", "Bob Anderson", "vendor.b@apexcomp.com", "+1-555-0102", "204 Tech Center Way", "Laptop, Laptops, Workstations", "Electronics", 680.0, "3-5 days", 4.6),
        # Colour Printer Vendors
        ("Vendor C", "Vendor C - PrintMasters", "Charlie Brown", "vendor.c@printmasters.com", "+1-555-0201", "45 Printway Avenue", "Colour Printer, Printers, Toners", "Electronics", 320.0, "2-3 days", 4.7),
        ("Vendor D", "Vendor D - OfficePrint Solutions", "David Miller", "vendor.d@officeprint.com", "+1-555-0202", "88 Graphic Park", "Colour Printer, Printers, Scanner", "Electronics", 340.0, "3-4 days", 4.4),
        # Whiteboard Markers Vendors
        ("Vendor E", "Vendor E - Classroom Essentials", "Emma Davis", "vendor.e@classroomessentials.com", "+1-555-0301", "12 Education Lane", "Whiteboard Markers, Markers, Stationery", "Stationery", 15.0, "1-2 days", 4.9),
        ("Vendor F", "Vendor F - WriteWell Supplies", "Frank Wilson", "vendor.f@writewell.com", "+1-555-0302", "73 Office Mart", "Whiteboard Markers, Pens, Dusters", "Stationery", 14.5, "2-3 days", 4.5),
        # HDMI Cable & IT Peripherals Vendors
        ("Vendor G", "Vendor G - ConnectPro Tech", "George Harris", "vendor.g@connectpro.com", "+1-555-0401", "56 Connectivity Hub", "HDMI Cable, DisplayPort, Adapters, IT Peripherals", "IT Accessories", 12.0, "1-2 days", 4.9),
        ("Vendor H", "Vendor H - CableLink Enterprises", "Helen Moore", "vendor.h@cablelink.com", "+1-555-0402", "99 AV Terminal Road", "HDMI Cable, Audio/Video Cables, Connectors", "IT Accessories", 11.5, "2-4 days", 4.6),
        # Sports Equipment Vendors
        ("Vendor I", "Vendor I - Champion Sports Gear", "Ian Wright", "vendor.i@championsports.com", "+1-555-0501", "33 Stadium Drive", "Football, Soccer Balls, Sports Equipment", "Sports Gear", 25.0, "2-3 days", 4.8),
        ("Vendor J", "Vendor J - ActiveLife Equipment", "Julia Roberts", "vendor.j@activelife.com", "+1-555-0502", "15 Fitness Plaza", "Football, Sports Accessories, Nets", "Sports Gear", 23.5, "3-5 days", 4.5),
        # Service Vendors (Point 16)
        ("Vendor S1", "Vendor S1 - CoolAir HVAC Services", "Kevin Vance", "vendor.s1@coolair.com", "+1-555-0601", "88 Industrial Park", "Computer Lab AC Maintenance Service, HVAC Repairs", "Maintenance", 350.0, "1-2 days", 4.8),
        ("Vendor S2", "Vendor S2 - LabTech Calibration Experts", "Linda Chen", "vendor.s2@labtech.com", "+1-555-0602", "12 Science Center", "Autoclave Calibration, Precision Lab Certification", "Calibration", 450.0, "3-5 days", 4.9)
    ]

    for v_name, comp_name, contact, email, phone, addr, prods, cat, price, deliv, rating in vendors:
        cursor.execute("""
            INSERT OR IGNORE INTO vendors (
                vendor_name, company_name, contact_person, email, phone,
                address, products_supplied, product_category, quoted_price,
                delivery_time, vendor_rating, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?)
        """, (v_name, comp_name, contact, email, phone, addr, prods, cat, price, deliv, rating, now_str))

    cursor.execute("SELECT id, vendor_name FROM vendors")
    vendor_map = {row["vendor_name"]: row["id"] for row in cursor.fetchall()}

    # 6. Associate Vendors with Products/Services
    vendor_item_pairs = [
        ("Vendor A", "Laptop", 650.0, 3, "Bulk discount available for over 10 units"),
        ("Vendor B", "Laptop", 680.0, 4, "Includes 2-year educational warranty"),
        ("Vendor C", "Colour Printer", 320.0, 2, "Includes starter toner cartridge"),
        ("Vendor D", "Colour Printer", 340.0, 3, "Free network configuration support"),
        ("Vendor E", "Whiteboard Markers", 15.0, 1, "Quick delivery, eco-friendly inks"),
        ("Vendor F", "Whiteboard Markers", 14.5, 2, "Bulk classroom discount pricing"),
        ("Vendor G", "HDMI Cable", 12.0, 2, "High quality braided cable, 4K certified"),
        ("Vendor H", "HDMI Cable", 11.5, 3, "Standard gold-plated connectors"),
        ("Vendor I", "Football", 25.0, 2, "High durability PU hand-stitched match footballs"),
        ("Vendor J", "Football", 23.5, 4, "Training grade balls with pump kit"),
        ("Vendor S1", "Computer Lab AC Maintenance Service", 350.0, 2, "Certified HVAC technician team"),
        ("Vendor S2", "Science Lab Autoclave Calibration Service", 450.0, 3, "NIST traceable calibration standards")
    ]

    for v_name, it_name, price, lead_days, notes in vendor_item_pairs:
        if v_name in vendor_map and it_name in item_map:
            v_id = vendor_map[v_name]
            i_id = item_map[it_name]
            cursor.execute("""
                INSERT OR IGNORE INTO vendor_products (vendor_id, item_id, standard_price, lead_time_days, notes)
                VALUES (?, ?, ?, ?, ?)
            """, (v_id, i_id, price, lead_days, notes))

    # 7. Seed Distinct Role Users (Point 17: Requester, Approver, Store, Procurement/Admin, Finance, Inspector, Vendor)
    users = [
        # 1. Chief Administrator / Procurement Head
        ("admin", "admin@school.edu", hash_password("admin123"), "Sarah Jenkins (Principal & Chief Admin)", "Admin", dept_map.get("ADMIN"), None),
        
        # 2. Department Approvers / Heads
        ("it.head", "it.head@school.edu", hash_password("head123"), "Dr. Robert Taylor (Head of IT)", "Department Head", dept_map.get("IT"), None),
        ("academic.head", "academic.head@school.edu", hash_password("head123"), "Prof. Eleanor Vance (Dean of Academics)", "Department Head", dept_map.get("ACAD"), None),
        ("sports.head", "sports.head@school.edu", hash_password("head123"), "Coach Michael Scott (Athletic Director)", "Department Head", dept_map.get("SPORT"), None),
        
        # 3. Department Requesters / Staff
        ("it.teacher", "it.teacher@school.edu", hash_password("teacher123"), "Alex Miller (IT Teacher / Requester)", "Department Staff", dept_map.get("IT"), None),
        ("science.teacher", "science.teacher@school.edu", hash_password("teacher123"), "Dr. Clara Zhang (Physics Teacher)", "Department Staff", dept_map.get("SCI"), None),
        ("sports.coach", "sports.coach@school.edu", hash_password("coach123"), "Marcus Flint (PE Coach / Requester)", "Department Staff", dept_map.get("SPORT"), None),
        
        # 4. Store & Warehouse Manager (Point 3 & 12: Stock Checks & Store Issues)
        ("store.manager", "store.manager@school.edu", hash_password("store123"), "Sam Nelson (Central Store & Warehouse Officer)", "Store Manager", dept_map.get("ADMIN"), None),
        
        # 5. Finance Officer (Point 7 & 15: Budget checks, Invoice 3-way match & Payment Approvals)
        ("finance.officer", "finance@school.edu", hash_password("finance123"), "Fiona Gallagher (Chief Financial Officer)", "Finance Officer", dept_map.get("ADMIN"), None),
        
        # 6. Technical Inspector (Point 12 & 14: Inspection & Acceptance/Rejection)
        ("tech.inspector", "inspector@school.edu", hash_password("inspect123"), "Marcus Reed (Systems & Technical Inspector)", "Technical Inspector", dept_map.get("IT"), None),
        
        # 7. Vendors
        ("vendor.g", "vendor.g@connectpro.com", hash_password("vendor123"), "George Harris (ConnectPro Tech)", "Vendor", None, vendor_map.get("Vendor G")),
        ("vendor.a", "vendor.a@laptopworld.com", hash_password("vendor123"), "Alice Walker (Laptop World)", "Vendor", None, vendor_map.get("Vendor A")),
        ("vendor.i", "vendor.i@championsports.com", hash_password("vendor123"), "Ian Wright (Champion Sports)", "Vendor", None, vendor_map.get("Vendor I")),
        ("vendor.s1", "vendor.s1@coolair.com", hash_password("vendor123"), "Kevin Vance (CoolAir HVAC Services)", "Vendor", None, vendor_map.get("Vendor S1"))
    ]

    for uname, email, hpwd, fname, role, d_id, v_id in users:
        cursor.execute("""
            INSERT INTO users (username, email, hashed_password, full_name, role, department_id, vendor_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(username) DO UPDATE SET
                email = excluded.email,
                hashed_password = excluded.hashed_password,
                full_name = excluded.full_name,
                role = excluded.role,
                department_id = excluded.department_id,
                vendor_id = excluded.vendor_id
        """, (uname, email, hpwd, fname, role, d_id, v_id, now_str))

    # Update department head references
    cursor.execute("SELECT id FROM users WHERE username = 'it.head'")
    it_head_row = cursor.fetchone()
    if it_head_row and "IT" in dept_map:
        cursor.execute("UPDATE departments SET head_user_id = ? WHERE id = ?", (it_head_row["id"], dept_map["IT"]))

    cursor.execute("SELECT id FROM users WHERE username = 'academic.head'")
    acad_head_row = cursor.fetchone()
    if acad_head_row and "ACAD" in dept_map:
        cursor.execute("UPDATE departments SET head_user_id = ? WHERE id = ?", (acad_head_row["id"], dept_map["ACAD"]))

    conn.commit()
    conn.close()
    print("Seed data loaded successfully with revised roles and catalogs.")

if __name__ == "__main__":
    seed_all()
