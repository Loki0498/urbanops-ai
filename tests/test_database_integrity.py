"""Upgrades, value rules, duplicates and connection handling."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from utils import database, records
from utils.database import get_connection, initialise_database
from utils.sample_data import load_sample_data

# The first UrbanOps tables, before later columns, indexes and rules existed.
FIRST_SCHEMA = """
CREATE TABLE projects (project_id INTEGER PRIMARY KEY AUTOINCREMENT, project_name TEXT NOT NULL,
    location TEXT NOT NULL, project_type TEXT NOT NULL, approved_budget REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'Planning', start_date TEXT, end_date TEXT, created_at TEXT);
CREATE TABLE sites (site_id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
    site_name TEXT NOT NULL, address TEXT, FOREIGN KEY (project_id) REFERENCES projects(project_id));
CREATE TABLE vendors (vendor_id INTEGER PRIMARY KEY AUTOINCREMENT, vendor_name TEXT NOT NULL,
    category TEXT NOT NULL, location TEXT, rating REAL DEFAULT 0, contact_email TEXT, status TEXT DEFAULT 'Active');
CREATE TABLE rfqs (rfq_id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
    description TEXT NOT NULL, request_date TEXT, status TEXT DEFAULT 'Open');
CREATE TABLE quotations (quotation_id INTEGER PRIMARY KEY AUTOINCREMENT, rfq_id INTEGER NOT NULL,
    vendor_id INTEGER NOT NULL, total_amount REAL NOT NULL, delivery_days INTEGER, payment_terms TEXT);
INSERT INTO projects (project_name, location, project_type) VALUES ('Old project', 'Pune', 'Other');
INSERT INTO sites (project_id, site_name) VALUES (1, 'Old site');
INSERT INTO vendors (vendor_name, category, rating) VALUES ('Old vendor', 'Other', 9), (' OLD VENDOR ', 'Other', 3);
INSERT INTO rfqs (project_id, description) VALUES (1, 'Old RFQ');
INSERT INTO quotations (rfq_id, vendor_id, total_amount, delivery_days) VALUES (1, 1, -5, 7), (1, 1, 200, NULL);
"""


@pytest.fixture
def old_database(isolated_database):
    isolated_database.parent.mkdir(parents=True)
    with closing(sqlite3.connect(isolated_database)) as connection:
        connection.executescript(FIRST_SCHEMA)
    return isolated_database


def run(statement, values=()):
    with closing(get_connection()) as connection, connection:
        return connection.execute(statement, values).fetchall()


def test_old_database_is_upgraded_without_losing_or_changing_rows(old_database):
    warnings = initialise_database()
    assert any("Old vendor" in w or "OLD VENDOR" in w for w in warnings)
    assert any("RFQ 1" in w for w in warnings)
    assert run("SELECT total_amount, delivery_days FROM quotations ORDER BY 1") == [(-5.0, 7), (200.0, None)]
    assert run("SELECT rating, rating_verification FROM vendors ORDER BY 1 DESC") == [
        (9.0, "Pending Verification"), (3.0, "Pending Verification")]
    assert run("SELECT site_name, status FROM sites") == [("Old site", "Planning")]


def test_old_rows_with_bad_values_can_still_be_edited_elsewhere(old_database):
    initialise_database()
    assert records.set_rating_verification(1, "Verified")
    with pytest.raises(sqlite3.IntegrityError):
        run("UPDATE vendors SET rating = 8 WHERE vendor_id = 1")


def test_unique_rules_start_once_duplicates_are_resolved(old_database):
    assert initialise_database()
    run("DELETE FROM quotations WHERE quotation_id = 1")
    run("UPDATE vendors SET vendor_name = 'Second vendor' WHERE vendor_id = 2")
    assert initialise_database() == []
    with pytest.raises(sqlite3.IntegrityError):
        run("INSERT INTO vendors (vendor_name, category) VALUES ('old VENDOR', 'Other')")


def test_failed_upgrade_is_undone_completely(old_database, monkeypatch):
    def fail(cursor):
        raise sqlite3.OperationalError("disk problem")
    monkeypatch.setattr(database, "_create_value_rules", fail)
    with pytest.raises(sqlite3.OperationalError):
        initialise_database()
    with closing(sqlite3.connect(old_database)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert len(connection.execute("PRAGMA table_info(sites)").fetchall()) == 4
        assert connection.execute("SELECT COUNT(*) FROM quotations").fetchone()[0] == 2


def test_initialising_many_times_at_once_is_safe():
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(lambda _: initialise_database(), range(24))) == [[]] * 24


def test_reading_works_while_another_program_holds_the_database(isolated_database):
    load_sample_data()
    with closing(sqlite3.connect(isolated_database)) as other:
        other.execute("BEGIN IMMEDIATE")
        assert initialise_database() == []
        assert len(records.load_quotations()) == 3


@pytest.mark.parametrize("column, value", [
    ("total_amount", 0), ("total_amount", -1), ("total_amount", "abc"), ("total_amount", float("inf")),
    ("total_amount", float("nan")), ("delivery_days", 0), ("delivery_days", -3), ("delivery_days", 2.5), ("delivery_days", "soon"),
])
def test_impossible_quotation_values_are_refused(column, value):
    load_sample_data()
    before = run("SELECT * FROM quotations")
    values = {"total_amount": 100, "delivery_days": 5, column: value}
    run("INSERT INTO vendors (vendor_name, category) VALUES ('New vendor', 'Other')")
    with pytest.raises(sqlite3.IntegrityError):
        records.add_quotation(1, 4, values["total_amount"], values["delivery_days"], "Cash")
    with pytest.raises(sqlite3.IntegrityError):
        run(f"UPDATE quotations SET {column} = ?", (value,))
    assert run("SELECT * FROM quotations") == before


@pytest.mark.parametrize("statement", [
    "UPDATE vendors SET rating = 99", "UPDATE vendors SET rating = -1", "UPDATE projects SET approved_budget = -1",
    "INSERT INTO site_logs (site_id, log_date, activity, actual_progress) VALUES (1, '2026-01-01', 'x', 101)",
    "INSERT INTO site_logs (site_id, log_date, activity, workers) VALUES (1, '2026-01-01', 'x', -1)",
    "INSERT INTO site_logs (site_id, log_date, activity, delay_days) VALUES (1, '2026-01-01', 'x', -1)",
])
def test_other_impossible_values_are_refused(statement):
    load_sample_data()
    with pytest.raises(sqlite3.IntegrityError):
        run(statement)


def test_simultaneous_saves_create_one_record():
    initialise_database()
    def save(number):
        return records.add_vendor(" Same Vendor " if number % 2 else "same vendor", "Other", "Pune", 3, "a@b.co", "Active")
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(save, range(24))) == 1


def test_duplicates_return_false_instead_of_an_error():
    load_sample_data()
    assert not records.add_project("pune smart infrastructure demo", "PUNE, Maharashtra ", "Other", 1, "Planning", "", "")
    assert not records.add_site(1, "Pune Central Construction Site", "x", "x", "Planning", "", "")
    assert not records.add_rfq(1, "supply of 500 bags of cement for foundation work", "", "Open")
    assert not records.add_quotation(1, 1, 5, 5, "Cash")


def test_text_is_stored_as_text_not_run_as_sql():
    initialise_database()
    nasty = "x'); DROP TABLE vendors; --"
    assert records.add_vendor(nasty, "Other", "Pune", 3, "a@b.co", "Active")
    assert records.load_vendors()["vendor_name"].tolist() == [nasty]


def test_linked_project_is_not_deleted():
    load_sample_data()
    assert records.delete_project(1) is False
    assert len(records.load_projects()) == 1
    assert records.delete_project(999) is False


def test_connections_are_closed_even_after_errors(monkeypatch):
    load_sample_data()
    opened = []
    def tracked():
        opened.append(get_connection())
        return opened[-1]
    monkeypatch.setattr(records, "get_connection", tracked)
    records.load_vendors()
    with pytest.raises(sqlite3.IntegrityError):
        records.add_rfq(999, "No such project", "", "Open")
    assert len(opened) == 2
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")
