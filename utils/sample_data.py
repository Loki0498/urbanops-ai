
from utils.database import initialise_database, get_connection


def load_sample_data():
    """Insert fictional UrbanOps demo records without duplicating them."""

    initialise_database()
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # 1. Project
        cursor.execute("""
            INSERT INTO projects (
                project_name, location, project_type,
                approved_budget, status, start_date, end_date
            )
            SELECT ?, ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM projects WHERE project_name = ?
            )
        """, (
            "Pune Smart Infrastructure Demo",
            "Pune, Maharashtra",
            "Urban Infrastructure",
            50000000,
            "In Progress",
            "2026-01-01",
            "2027-12-31",
            "Pune Smart Infrastructure Demo"
        ))

        project_id = cursor.execute("""
            SELECT project_id FROM projects
            WHERE project_name = ?
        """, ("Pune Smart Infrastructure Demo",)).fetchone()[0]

                # 2. Site - add only if the project has no site
        cursor.execute("""
            INSERT INTO sites (
                project_id, site_name, address,
                site_manager, status, start_date, expected_end_date
            )
            SELECT ?, ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM sites WHERE project_id = ?
            )
        """, (
            project_id,
            "Pune Central Construction Site",
            "Pune, Maharashtra",
            "Demo Site Manager",
            "In Progress",
            "2026-01-01",
            "2027-12-31",
            project_id
        ))
        # 3. Vendors
        vendors = [
            ("ABC Construction Supplies", 4.5,
             "abc.demo@example.com", "Verified"),
            ("Pune BuildMart", 4.0,
             "punebuildmart.demo@example.com", "Pending Verification"),
            ("Metro Civil Supplies", 4.5,
             "metrocivil.demo@example.com", "Pending Verification")
        ]

        vendor_ids = {}

        for name, rating, email, verification in vendors:
            cursor.execute("""
                INSERT INTO vendors (
                    vendor_name, category, location, rating,
                    contact_email, status, rating_verification
                )
                SELECT ?, ?, ?, ?, ?, ?, ?
                WHERE NOT EXISTS (
                    SELECT 1 FROM vendors
                    WHERE LOWER(TRIM(vendor_name)) = LOWER(TRIM(?))
                )
            """, (
                name, "Construction Materials", "Pune, Maharashtra",
                rating, email, "Active", verification, name
            ))

            vendor_ids[name] = cursor.execute("""
                SELECT vendor_id FROM vendors
                WHERE LOWER(TRIM(vendor_name)) = LOWER(TRIM(?))
            """, (name,)).fetchone()[0]

        # 4. RFQ
        cursor.execute("""
            INSERT INTO rfqs (
                project_id, description, request_date, status
            )
            SELECT ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM rfqs
                WHERE project_id = ? AND description = ?
            )
        """, (
            project_id,
            "Supply of 500 bags of cement for foundation work",
            "2026-12-27", "Open",
            project_id,
            "Supply of 500 bags of cement for foundation work"
        ))

        rfq_id = cursor.execute("""
            SELECT rfq_id FROM rfqs
            WHERE project_id = ? AND description = ?
        """, (
            project_id,
            "Supply of 500 bags of cement for foundation work"
        )).fetchone()[0]

        # 5. Quotations
        quotations = [
            ("ABC Construction Supplies", 250000, 7),
            ("Pune BuildMart", 265000, 5),
            ("Metro Civil Supplies", 240000, 12)
        ]

        for name, amount, days in quotations:
            cursor.execute("""
                INSERT INTO quotations (
                    rfq_id, vendor_id, total_amount,
                    delivery_days, payment_terms
                )
                SELECT ?, ?, ?, ?, ?
                WHERE NOT EXISTS (
                    SELECT 1 FROM quotations
                    WHERE rfq_id = ? AND vendor_id = ?
                )
            """, (
                rfq_id, vendor_ids[name], amount, days,
                "50% Advance, 50% on Delivery",
                rfq_id, vendor_ids[name]
            ))

        connection.commit()
        print("UrbanOps fictional sample data loaded successfully.")

    finally:
        connection.close()


if __name__ == "__main__":
    load_sample_data()
