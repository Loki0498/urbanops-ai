import sqlite3
from contextlib import closing
from pathlib import Path

# Find the main UrbanOps project folder
BASE_DIR = Path(__file__).resolve().parent.parent

# Store the database inside the database folder
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "urbanops.db"


# Raise this number whenever _create_schema changes.
SCHEMA_VERSION = 1

_IS_NUMBER = "typeof(NEW.{0}) IN ('integer', 'real')"

# Values that would make totals or rankings wrong are refused for new and
# edited records. Existing rows are never changed or deleted.
_VALUE_RULES = {
    "quotations": (
        ("total_amount", _IS_NUMBER.format("total_amount")
         + " AND NEW.total_amount > 0 AND NEW.total_amount < 1e13",
         "Quotation amount must be greater than zero"),
        ("delivery_days", "NEW.delivery_days IS NULL OR "
         "(typeof(NEW.delivery_days) = 'integer' AND NEW.delivery_days > 0)",
         "Delivery days must be a whole number greater than zero"),
    ),
    "vendors": (
        ("rating", "NEW.rating IS NULL OR ("
         + _IS_NUMBER.format("rating") + " AND NEW.rating BETWEEN 0 AND 5)",
         "Vendor rating must be between 0 and 5"),
    ),
    "projects": (
        ("approved_budget", _IS_NUMBER.format("approved_budget")
         + " AND NEW.approved_budget >= 0 AND NEW.approved_budget < 1e15",
         "Approved budget cannot be negative"),
    ),
    "site_logs": tuple(
        (column, f"NEW.{column} IS NULL OR (" + _IS_NUMBER.format(column)
         + f" AND NEW.{column} BETWEEN 0 AND {highest})",
         f"{column} is outside the allowed range")
        for column, highest in (
            ("planned_progress", 100), ("actual_progress", 100),
            ("workers", 1000000), ("delay_days", 36500),
        )
    ),
}


def get_connection():
    """Create a safely configured UrbanOps database connection."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _create_value_rules(cursor):
    for table, rules in _VALUE_RULES.items():
        for column, condition, message in rules:
            for event in ("INSERT", f"UPDATE OF {column}"):
                name = f"check_{table}_{column}_{event.split()[0].lower()}"
                cursor.execute(f"DROP TRIGGER IF EXISTS {name}")
                cursor.execute(
                    f"CREATE TRIGGER {name} BEFORE {event} ON {table} "
                    f"WHEN NOT ({condition}) "
                    f"BEGIN SELECT RAISE(ABORT, '{message}'); END"
                )


def _create_schema(cursor):
    """Create or upgrade the tables. Nothing is deleted from existing data."""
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

    _create_value_rules(cursor)


def _create_unique_index(cursor, name, target):
    """Create a unique index unless existing rows already break it."""
    try:
        cursor.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {target}")
    except sqlite3.IntegrityError:
        return False
    return True


def initialise_database():
    """Create or upgrade the database and return warnings about its data.

    Older databases may already contain duplicates. They are reported so that
    a person can review them; nothing is merged or deleted.
    """
    warnings = []
    with closing(get_connection()) as connection, connection:
        cursor = connection.cursor()
        if cursor.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
            # Only one process may upgrade; a failure undoes the whole upgrade.
            cursor.execute("BEGIN IMMEDIATE")
            _create_schema(cursor)
            cursor.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

        if not _create_unique_index(
            cursor, "idx_unique_vendor_name", "vendors(LOWER(TRIM(vendor_name)))"
        ):
            for name, ids in cursor.execute("""
                SELECT MIN(vendor_name), GROUP_CONCAT(vendor_id) FROM vendors
                GROUP BY LOWER(TRIM(vendor_name)) HAVING COUNT(*) > 1
            """):
                warnings.append(f"Vendor '{name}' is registered more than once (IDs {ids}).")

        if not _create_unique_index(
            cursor, "idx_unique_rfq_vendor", "quotations(rfq_id, vendor_id)"
        ):
            for rfq, vendor, ids in cursor.execute("""
                SELECT rfq_id, vendor_id, GROUP_CONCAT(quotation_id) FROM quotations
                GROUP BY rfq_id, vendor_id HAVING COUNT(*) > 1
            """):
                warnings.append(
                    f"RFQ {rfq} has more than one quotation from vendor {vendor} "
                    f"(quotation IDs {ids})."
                )
    return warnings


if __name__ == "__main__":
    for warning in initialise_database():
        print(f"WARNING: {warning}")
    print(f"UrbanOps database is ready: {DB_PATH}")
