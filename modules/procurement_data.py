"""Reads RFQ and quotation records for the AI assistant."""
import sqlite3

from utils.database import get_connection


def _one_line(value, missing="Not recorded"):
    """Keep a stored value on one line, so typed text cannot imitate a record."""
    return " ".join(str(value).split()) if value not in (None, "") else missing


def get_available_rfqs():
    """Return RFQs available in the UrbanOps database."""

    connection = get_connection()
    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute("""
            SELECT
                r.rfq_id,
                r.description,
                r.status,
                p.project_name
            FROM rfqs r
            JOIN projects p
                ON r.project_id = p.project_id
            ORDER BY r.rfq_id DESC
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_rfq_context(rfq_id):
    """Retrieve actual vendor quotations for a selected RFQ."""

    connection = get_connection()
    connection.row_factory = sqlite3.Row

    try:
        query = """
            SELECT
                r.rfq_id,
                r.description,
                r.status AS rfq_status,
                p.project_name,
                q.quotation_id,
                v.vendor_id,
                v.vendor_name,
                v.rating,
                v.rating_verification,
                v.status AS vendor_status,
                q.total_amount,
                q.delivery_days,
                q.payment_terms
            FROM rfqs r
            JOIN projects p
                ON r.project_id = p.project_id
            JOIN quotations q
                ON r.rfq_id = q.rfq_id
            JOIN vendors v
                ON q.vendor_id = v.vendor_id
            WHERE r.rfq_id = ?
            ORDER BY q.total_amount ASC
        """

        rows = connection.execute(
            query, (rfq_id,)
        ).fetchall()

        if not rows:
            return "No vendor quotations found for this RFQ."

        first = rows[0]

        context = [
            f"Project: {_one_line(first['project_name'])}",
            f"RFQ ID: {first['rfq_id']}",
            f"RFQ Description: {_one_line(first['description'])}",
            f"RFQ Status: {_one_line(first['rfq_status'])}",
            "",
            "Vendor Quotations:"
        ]

        for index, row in enumerate(rows, start=1):
            days = row['delivery_days']
            delivery = 'Not recorded' if days is None else f'{days} days'
            context.extend([
                f"\nVendor {index}: {_one_line(row['vendor_name'])}",
                f"Vendor ID: {row['vendor_id']}",
                f"Quotation ID: {row['quotation_id']}",
                f"Quotation Amount: INR {row['total_amount']:,.2f}",
                f"Delivery Period: {delivery}",
                f"Payment Terms: {_one_line(row['payment_terms'])}",
                f"Vendor Rating: {_one_line(row['rating'])}",
                f"Rating Verification: {_one_line(row['rating_verification'])}",
                f"Vendor Status: {_one_line(row['vendor_status'])}"
            ])

        context.append(
            "\nNote: Database information is factual input. "
            "Ratings and verification status must not be "
            "treated as independently verified unless recorded "
            "as Verified."
        )

        return "\n".join(context)

    finally:
        connection.close()
