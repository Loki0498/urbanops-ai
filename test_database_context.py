"""Isolated database regression tests; never read or mutate a developer's DB."""
import sqlite3

import pytest

from modules.procurement_data import get_available_rfqs, get_rfq_context
from utils import database
from utils.sample_data import load_sample_data


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_DIR", tmp_path / "database")
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "database" / "urbanops.db")
    database.initialise_database()
    yield database.DB_PATH


def test_sample_data_is_idempotent_and_context_is_readable(isolated_database):
    load_sample_data()
    load_sample_data()

    rfqs = get_available_rfqs()
    assert len(rfqs) == 1
    assert rfqs[0]["description"]

    context = get_rfq_context(rfqs[0]["rfq_id"])
    assert "Vendor Quotations" in context
    assert context.count("Quotation ID:") == 3


def test_database_enforces_foreign_keys(isolated_database):
    with database.get_connection() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO rfqs (project_id, description) VALUES (?, ?)",
                (999999, "RFQ with missing project"),
            )


def test_legacy_duplicate_quotations_do_not_break_initialisation(isolated_database):
    with database.get_connection() as connection:
        # Simulate a pre-index legacy database that already allowed duplicates.
        connection.execute("DROP INDEX idx_unique_rfq_vendor")
        project = connection.execute(
            "INSERT INTO projects (project_name, location, project_type) "
            "VALUES (?, ?, ?)",
            ("Legacy project", "Pune", "Infrastructure"),
        ).lastrowid
        vendor = connection.execute(
            "INSERT INTO vendors (vendor_name, category) VALUES (?, ?)",
            ("Legacy vendor", "Materials"),
        ).lastrowid
        rfq = connection.execute(
            "INSERT INTO rfqs (project_id, description) VALUES (?, ?)",
            (project, "Legacy RFQ"),
        ).lastrowid
        for amount in (100.0, 110.0):
            connection.execute(
                "INSERT INTO quotations "
                "(rfq_id, vendor_id, total_amount) VALUES (?, ?, ?)",
                (rfq, vendor, amount),
            )

    # Existing duplicates are preserved and reported, not deleted.
    database.initialise_database()

    with database.get_connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM quotations WHERE rfq_id = ? AND vendor_id = ?",
            (rfq, vendor),
        ).fetchone()[0]
        index = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'index' AND name = 'idx_unique_rfq_vendor'"
        ).fetchone()

    assert count == 2
    assert index is None
