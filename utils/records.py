"""Reads and writes UrbanOps records. Every connection is always closed.

The add_* functions check for a duplicate and insert in one SQL statement, so
two people saving at the same moment cannot create the same record twice.
They return True when a record was created and False when it already existed.
"""
import sqlite3
from contextlib import closing

import pandas as pd

from utils.database import get_connection


def _read(query):
    with closing(get_connection()) as connection:
        return pd.read_sql_query(query, connection)


def _write(statement, values):
    """Run one statement and return the number of rows it changed."""
    with closing(get_connection()) as connection, connection:
        return connection.execute(statement, values).rowcount


def load_projects():
    return _read("SELECT * FROM projects ORDER BY project_id DESC")


def add_project(project_name, location, project_type, approved_budget,
                status, start_date, end_date):
    return _write(
        """
        INSERT INTO projects (project_name, location, project_type,
                              approved_budget, status, start_date, end_date)
        SELECT :name, :location, :type, :budget, :status, :start, :end
        WHERE NOT EXISTS (
            SELECT 1 FROM projects
            WHERE LOWER(TRIM(project_name)) = LOWER(TRIM(:name))
              AND LOWER(TRIM(location)) = LOWER(TRIM(:location))
        )
        """,
        {"name": project_name, "location": location, "type": project_type,
         "budget": approved_budget, "status": status,
         "start": str(start_date), "end": str(end_date)},
    ) == 1


def delete_project(project_id):
    """Delete a project. Return False if sites, RFQs or expenses still use it."""
    try:
        return _write("DELETE FROM projects WHERE project_id = ?", (project_id,)) == 1
    except sqlite3.IntegrityError:
        return False


def load_sites():
    return _read("""
        SELECT sites.*, projects.project_name
        FROM sites JOIN projects ON sites.project_id = projects.project_id
        ORDER BY sites.site_id DESC
    """)


def add_site(project_id, site_name, address, site_manager,
             status, start_date, expected_end_date):
    return _write(
        """
        INSERT INTO sites (project_id, site_name, address, site_manager,
                           status, start_date, expected_end_date)
        SELECT :project, :name, :address, :manager, :status, :start, :end
        WHERE NOT EXISTS (
            SELECT 1 FROM sites
            WHERE project_id = :project
              AND LOWER(TRIM(site_name)) = LOWER(TRIM(:name))
        )
        """,
        {"project": project_id, "name": site_name, "address": address,
         "manager": site_manager, "status": status,
         "start": str(start_date), "end": str(expected_end_date)},
    ) == 1


def load_site_logs():
    return _read("""
        SELECT site_logs.*, sites.site_name, projects.project_name
        FROM site_logs
        JOIN sites ON site_logs.site_id = sites.site_id
        JOIN projects ON sites.project_id = projects.project_id
        ORDER BY site_logs.log_date DESC, site_logs.log_id DESC
    """)


def add_site_log(site_id, log_date, activity, workers, planned_progress,
                 actual_progress, delay_days, safety_observation):
    _write(
        """
        INSERT INTO site_logs (site_id, log_date, activity, workers,
                               planned_progress, actual_progress,
                               delay_days, safety_observation)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (site_id, str(log_date), activity, workers, planned_progress,
         actual_progress, delay_days, safety_observation),
    )


def load_vendors():
    return _read("SELECT * FROM vendors ORDER BY vendor_id DESC")


def add_vendor(vendor_name, category, location, rating, contact_email, status):
    return _write(
        """
        INSERT INTO vendors (vendor_name, category, location,
                             rating, contact_email, status)
        SELECT :name, :category, :location, :rating, :email, :status
        WHERE NOT EXISTS (
            SELECT 1 FROM vendors
            WHERE LOWER(TRIM(vendor_name)) = LOWER(TRIM(:name))
        )
        """,
        {"name": vendor_name, "category": category, "location": location,
         "rating": rating, "email": contact_email, "status": status},
    ) == 1


def set_rating_verification(vendor_id, verification):
    return _write(
        "UPDATE vendors SET rating_verification = ? WHERE vendor_id = ?",
        (verification, vendor_id),
    ) == 1


def load_rfqs():
    return _read("""
        SELECT rfqs.*, projects.project_name
        FROM rfqs JOIN projects ON rfqs.project_id = projects.project_id
        ORDER BY rfqs.rfq_id DESC
    """)


def add_rfq(project_id, description, request_date, status):
    return _write(
        """
        INSERT INTO rfqs (project_id, description, request_date, status)
        SELECT :project, :description, :date, :status
        WHERE NOT EXISTS (
            SELECT 1 FROM rfqs
            WHERE project_id = :project
              AND LOWER(TRIM(description)) = LOWER(TRIM(:description))
        )
        """,
        {"project": project_id, "description": description,
         "date": str(request_date), "status": status},
    ) == 1


def load_quotations():
    return _read("""
        SELECT quotations.*,
               rfqs.description AS rfq_description,
               vendors.vendor_name,
               vendors.rating AS vendor_rating,
               vendors.rating_verification,
               vendors.status AS vendor_status
        FROM quotations
        JOIN rfqs ON quotations.rfq_id = rfqs.rfq_id
        JOIN vendors ON quotations.vendor_id = vendors.vendor_id
        ORDER BY quotations.quotation_id DESC
    """)


def add_quotation(rfq_id, vendor_id, total_amount, delivery_days, payment_terms):
    return _write(
        """
        INSERT INTO quotations (rfq_id, vendor_id, total_amount,
                                delivery_days, payment_terms)
        SELECT :rfq, :vendor, :amount, :days, :terms
        WHERE NOT EXISTS (
            SELECT 1 FROM quotations
            WHERE rfq_id = :rfq AND vendor_id = :vendor
        )
        """,
        {"rfq": rfq_id, "vendor": vendor_id, "amount": total_amount,
         "days": delivery_days, "terms": payment_terms},
    ) == 1


def set_vendor_status(vendor_id, status):
    return _write("UPDATE vendors SET status = ? WHERE vendor_id = ?", (status, vendor_id)) == 1


def delete_quotation(quotation_id):
    return _write("DELETE FROM quotations WHERE quotation_id = ?", (quotation_id,)) == 1
