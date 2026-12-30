import sqlite3
from pathlib import Path

# Find the main UrbanOps project folder
BASE_DIR = Path(__file__).resolve().parent.parent

# Store the database inside the database folder
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "urbanops.db"


def get_connection():
    """Create a safely configured UrbanOps database connection."""
    DB_DIR.mkdir(parents=True, exist_ok=True)

    try:
        connection = sqlite3.connect(
            DB_PATH,
            timeout=30
        )

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")

        return connection

    except sqlite3.Error:
        raise

def initialise_database():
    """Create the initial UrbanOps database tables."""

    connection = get_connection()
    try:
        cursor = connection.cursor()

        # 1. Projects
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                project_id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL,
                location TEXT NOT NULL,
                project_type TEXT NOT NULL,
                approved_budget REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'Planning',
                start_date TEXT,
                end_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Sites
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sites (
                site_id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                site_name TEXT NOT NULL,
                address TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(project_id)
            )
        """)


        # Add additional site-management fields
        existing_columns = {
            row[1] for row in cursor.execute(
                "PRAGMA table_info(sites)"
            ).fetchall()
        }

        new_columns = {
            "site_manager": "TEXT",
            "status": "TEXT NOT NULL DEFAULT 'Planning'",
            "start_date": "TEXT",
            "expected_end_date": "TEXT"
        }

        for column_name, column_type in new_columns.items():
            if column_name not in existing_columns:
                cursor.execute(
                    f"ALTER TABLE sites ADD COLUMN {column_name} {column_type}"
                )


        # 3. Vendors
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vendors (
                vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
                vendor_name TEXT NOT NULL,
                category TEXT NOT NULL,
                location TEXT,
                rating REAL DEFAULT 0,
                contact_email TEXT,
                status TEXT DEFAULT 'Active'
            )
        """)

           # Add vendor rating verification field for existing databases
        existing_vendor_columns = {
            row[1] for row in cursor.execute(
                "PRAGMA table_info(vendors)"
            ).fetchall()
        }

        if "rating_verification" not in existing_vendor_columns:
            cursor.execute("""
                ALTER TABLE vendors
                ADD COLUMN rating_verification TEXT
                NOT NULL DEFAULT 'Pending Verification'
            """)

        # 4. Requests for Quotations (RFQs)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rfqs (
                rfq_id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                request_date TEXT,
                status TEXT DEFAULT 'Open',
                FOREIGN KEY (project_id) REFERENCES projects(project_id)
            )
        """)

        # 5. Vendor Quotations
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quotations (
                quotation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                rfq_id INTEGER NOT NULL,
                vendor_id INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                delivery_days INTEGER,
                payment_terms TEXT,
                FOREIGN KEY (rfq_id) REFERENCES rfqs(rfq_id),
                FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id)
            )
        """)

        # 6. Site Activity Logs
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS site_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                activity TEXT NOT NULL,
                workers INTEGER DEFAULT 0,
                planned_progress REAL DEFAULT 0,
                actual_progress REAL DEFAULT 0,
                delay_days INTEGER DEFAULT 0,
                safety_observation TEXT,
                FOREIGN KEY (site_id) REFERENCES sites(site_id)
            )
        """)

        # 7. Project Expenses
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                expense_date TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                approval_status TEXT DEFAULT 'Pending',
                FOREIGN KEY (project_id) REFERENCES projects(project_id)
            )
        """)

        # Prevent duplicate vendor names where existing data permits it.
        # Do not block application startup if a legacy database already has
        # duplicate names; report them so they can be reviewed and resolved.
        duplicate_vendors = cursor.execute("""
            SELECT LOWER(TRIM(vendor_name)) AS normalized_name,
                   GROUP_CONCAT(vendor_id) AS vendor_ids,
                   COUNT(*) AS record_count
            FROM vendors
            GROUP BY LOWER(TRIM(vendor_name))
            HAVING COUNT(*) > 1
        """).fetchall()

        if duplicate_vendors:
            print(
                "WARNING: Duplicate vendor names were found. "
                "The unique vendor-name index was not created. "
                "Review vendor records before merging or deleting anything."
            )
            for duplicate in duplicate_vendors:
                print(
                    f"Duplicate '{duplicate[0]}' in vendor IDs: "
                    f"{duplicate[1]}"
                )
        else:
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_unique_vendor_name
                ON vendors(LOWER(TRIM(vendor_name)))
            """)

        # Prevent duplicate quotations for one RFQ/vendor pair when legacy
        # data permits it. Preserve startup when older databases already
        # contain duplicates so users can review them without data loss.
        duplicate_quotations = cursor.execute("""
            SELECT rfq_id, vendor_id, GROUP_CONCAT(quotation_id) AS quotation_ids,
                   COUNT(*) AS record_count
            FROM quotations
            GROUP BY rfq_id, vendor_id
            HAVING COUNT(*) > 1
        """).fetchall()

        if duplicate_quotations:
            print(
                "WARNING: Duplicate RFQ/vendor quotations were found. "
                "The unique quotation index was not created. "
                "Review duplicate quotation records before resolving them."
            )
            for duplicate in duplicate_quotations:
                print(
                    f"Duplicate quotations for RFQ {duplicate[0]}, "
                    f"vendor {duplicate[1]}: {duplicate[2]}"
                )
        else:
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_unique_rfq_vendor
                ON quotations(rfq_id, vendor_id)
            """)

            connection.commit()
        finally:
            connection.close()

        print("UrbanOps database created successfully!")
        print(f"Database location: {DB_PATH}")


if __name__ == "__main__":
    initialise_database()
