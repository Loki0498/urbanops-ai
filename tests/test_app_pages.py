"""Starts the real app: every page, empty and with data, and the saving forms."""
from datetime import date, timedelta

import pytest

from utils import records
from utils.database import get_connection
from utils.sample_data import load_sample_data

PAGES = [
    "Dashboard", "Register Project", "Project Records", "Register Site", "Site Records", "Site Activity",
    "Progress Dashboard", "Register Vendor", "Vendor Records", "Create RFQ", "RFQ Records",
    "Enter Vendor Quotation", "Quotation Records", "Quotation Comparison", "Procurement Insights",
    "Procurement Recommendation", "Procurement AI Assistant", "Document Intelligence",
]


def field(app, kind, label):
    return next(item for item in getattr(app, kind) if item.label == label)


def press(app, label):
    app = field(app, "button", label).click().run()
    assert not app.exception
    return app


def test_page_list_is_complete(open_page):
    assert open_page("Dashboard").sidebar.radio[0].options == PAGES


@pytest.mark.parametrize("with_data", [False, True])
@pytest.mark.parametrize("page", PAGES)
def test_page_opens(open_page, page, with_data):
    if with_data:
        load_sample_data()
        records.add_site_log(1, "2026-12-01", "Digging", 5, 50, 40, 2, "Helmets worn")
    app = open_page(page)
    assert not app.error


def test_whole_workflow_through_the_forms(open_page):
    app = open_page("Register Project")
    field(app, "text_input", "Project Name").input("Metro Line")
    field(app, "text_input", "Project Location").input("Pune")
    assert "registered successfully" in press(app, "Save Project").success[0].value
    assert "already exists" in press(app, "Save Project").warning[0].value

    app = open_page("Register Site")
    field(app, "text_input", "Site Name").input("North")
    field(app, "text_area", "Site Address").input("Road 1")
    field(app, "text_input", "Site Manager").input("Asha")
    assert press(app, "Save Site").success
    assert press(app, "Save Site").warning

    app = open_page("Site Activity")
    field(app, "text_area", "Activity Description").input("Digging")
    assert press(app, "Save Site Activity").success

    app = open_page("Register Vendor")
    field(app, "text_input", "Vendor Name").input("Alpha")
    field(app, "text_input", "Vendor Location").input("Pune")
    field(app, "text_input", "Contact Email").input("a@example.com")
    assert press(app, "Save Vendor").success
    assert press(app, "Save Vendor").warning

    app = open_page("Create RFQ")
    field(app, "text_area", "Material / Service Requirements").input("Cement")
    assert press(app, "Save RFQ").success
    assert press(app, "Save RFQ").warning

    app = open_page("Enter Vendor Quotation")
    assert press(app, "Save Quotation").success
    assert press(app, "Save Quotation").warning

    counts = [len(load()) for load in (
        records.load_projects, records.load_sites, records.load_site_logs,
        records.load_vendors, records.load_rfqs, records.load_quotations)]
    assert counts == [1, 1, 1, 1, 1, 1]


def test_invalid_form_input_is_refused(open_page):
    load_sample_data()
    app = open_page("Site Activity")
    field(app, "text_area", "Activity Description").input("Digging")
    field(app, "date_input", "Activity Date").set_value(date.today() + timedelta(days=2))
    assert "future" in press(app, "Save Site Activity").error[0].value

    app = open_page("Register Vendor")
    field(app, "text_input", "Vendor Name").input("Alpha")
    field(app, "text_input", "Vendor Location").input("Pune")
    field(app, "text_input", "Contact Email").input("not-an-email")
    assert "valid email" in press(app, "Save Vendor").error[0].value
    assert len(records.load_vendors()) == 3 and records.load_site_logs().empty


def test_project_deletion_needs_confirmation_and_no_linked_records(open_page):
    load_sample_data()
    app = open_page("Project Records")
    assert "confirm" in press(app, "Delete Selected Project").warning[0].value
    app.checkbox[0].check()
    assert "No data was deleted" in press(app, "Delete Selected Project").error[0].value
    assert len(records.load_projects()) == 1


def test_rating_verification_is_saved(open_page):
    load_sample_data()
    app = open_page("Vendor Records")
    field(app, "selectbox", "Verification status for Metro Civil Supplies").set_value("Not Verified")
    press(app, "Save status for Metro Civil Supplies")
    vendors = records.load_vendors().set_index("vendor_name")
    assert vendors.loc["Metro Civil Supplies", "rating_verification"] == "Not Verified"


def test_duplicate_records_in_an_old_database_are_shown(open_page):
    load_sample_data()
    with get_connection() as connection:
        connection.execute("DROP INDEX idx_unique_vendor_name")
        connection.execute("INSERT INTO vendors (vendor_name, category) VALUES ('pune buildmart', 'Other')")
    app = open_page("Dashboard")
    assert "registered more than once" in app.sidebar.warning[0].value
