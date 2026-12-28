import sqlite3

connection = sqlite3.connect("database/urbanops.db")

try:
    connection.execute("""
        INSERT INTO quotations (
            rfq_id,
            vendor_id,
            total_amount,
            delivery_days,
            payment_terms
        )
        VALUES (?, ?, ?, ?, ?)
    """, (1, 1, 999999, 10, "Test"))

    connection.commit()
    print("WARNING: Duplicate quotation was accepted.")

except sqlite3.IntegrityError:
    print("SUCCESS: Duplicate quotation was blocked.")

finally:
    connection.close()