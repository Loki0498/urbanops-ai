"""Layouts and wording that earlier versions read wrongly or dropped silently."""
import io
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Table

from modules import document_processing
from modules.document_processing import extract_project_information, parse_days, read_pdf
from modules.payment_terms import is_full_advance, payment_schedule
from modules.pdf_extraction import extract_vendor_quotations, read_vendor_quotations
from modules.procurement_risk import analyze_procurement_risks, calculate_procurement_risk_score
from modules.reports import generate_procurement_decision_report_pdf

SAMPLE = Path(__file__).resolve().parent.parent / "Reports" / "urbanops_sample_project_procurement_report.pdf"
HEAD = "Vendor Quotations\nVendor Quotation (INR) Delivery Payment Terms\n"


def rows(text):
    return [
        (q["Vendor Name"], q["Quotation Amount (INR)"], q["Delivery Period (Days)"], q["Payment Terms"])
        for q in extract_vendor_quotations(text)
    ]


def quote(vendor="Vendor A", amount=100000.0, days=7, terms="50% advance, 50% on delivery"):
    return {"Vendor Name": vendor, "Quotation Amount (INR)": amount,
            "Delivery Period (Days)": days, "Payment Terms": terms}


def make_pdf(*pages):
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    for lines in pages:
        for number, line in enumerate(lines):
            page.drawString(40, 800 - 18 * number, line)
        page.showPage()
    page.save()
    return buffer.getvalue()


def lock(data, user="", owner="owner", algorithm="AES-256"):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(user, owner, algorithm=algorithm)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# ---------- quotations ----------

@pytest.mark.parametrize("row, expected", [
    ("ABC Traders 2,50,000 2 weeks 100% advance", ("ABC Traders", 250000.0, 14, "100% advance")),
    ("ABC Traders ₹2,50,000/- 7 days 100% advance", ("ABC Traders", 250000.0, 7, "100% advance")),
    ("ABC Traders Rs. 250000.50 7 calendar days Cash", ("ABC Traders", 250000.5, 7, "Cash")),
    ("1. ABC Traders 2,50,000 7 days 100% advance", ("ABC Traders", 250000.0, 7, "100% advance")),
    ("Vendor 1 250,000 7 days Cash", ("Vendor 1", 250000.0, 7, "Cash")),
])
def test_clear_rows_are_read(row, expected):
    assert rows(HEAD + row) == [expected]


@pytest.mark.parametrize("row", [
    "ABC Traders 2,50,000 1 month 100% advance",
    "ABC Traders 2,50,000 7-10 days 100% advance",
    "ABC Traders 2,50,000 7 to 10 days 100% advance",
    "ABC Traders 2,50,000 10 working days 100% advance",
    "ABC Traders USD 5,000 7 days 100% advance",
    "ABC Traders $5,000 7 days 100% advance",
    "ABC Traders 500 250000 7 days 100% advance",
    "ABC Traders 500 250000 7 100% advance",
    "ABC Traders 250,000 45,000 295,000 7 days 100% advance",
    "ABC Traders INR 500 INR 250,000 7 days 100% advance",
    "ABC Traders ₹2.5 lakh 7 days 100% advance",
    "ABC Traders 2,50 7 days 100% advance",
    "ABC Traders 2,50,000 7 days",
    "ABC Traders -2,50,000 7 days Cash",
    "x " * 5000 + "2,50,000 7 days Cash",
])
def test_unclear_rows_are_reported_instead_of_guessed(row):
    quotations, unread = read_vendor_quotations(HEAD + row)
    assert quotations == []
    assert unread == [" ".join(row.split())]


@pytest.mark.parametrize("header", [
    "Vendor Quotation (USD) Delivery Payment Terms",
    "Vendor Quotation (INR lakh) Delivery Payment Terms",
])
def test_foreign_or_scaled_column_heading_blocks_every_row(header):
    quotations, unread = read_vendor_quotations(f"Vendor Quotations\n{header}\nABC Traders 250000 7 days Cash")
    assert quotations == [] and any("ABC Traders" in line for line in unread)


def test_days_may_be_given_only_in_the_column_heading():
    text = "Vendor Quotations\nVendor Amount (INR) Delivery (days) Payment Terms\nABC Traders 2,50,000 7 Cash"
    assert rows(text) == [("ABC Traders", 250000.0, 7, "Cash")]


@pytest.mark.parametrize("heading", [
    "Vendor Quotations:", "5) Vendor Quotations", "Supplier Quotations", "Quotations Received", "VENDOR QUOTATION SUMMARY",
])
def test_heading_variants(heading):
    assert len(rows(f"{heading}\nABC Traders INR 2,50,000 7 days Cash")) == 1


def test_all_numbered_rows_are_read_and_the_next_heading_stops():
    text = HEAD + ("1. ABC Traders 2,50,000 7 days Cash\n2. Pune Mart USD 5,000 3 days Cash\n"
                   "3. Metro 2,40,000 12 days Cash\n6. Risks and Action Items\nOther 1,00,000 5 days Cash")
    quotations, unread = read_vendor_quotations(text)
    assert [q["Vendor Name"] for q in quotations] == ["ABC Traders", "Metro"]
    assert unread == ["2. Pune Mart USD 5,000 3 days Cash"]


def test_contents_page_and_page_breaks_do_not_hide_the_table():
    text = ("Contents\n1. Overview\n5. Vendor Quotations\n6. Risks\n--- Page 2 ---\n5. Vendor Quotations\n"
            "ABC Traders INR 2,50,000 7 days Cash\n--- Page 3 ---\nMetro INR 2,40,000 12 days Cash\n6. Risks\n")
    quotations, unread = read_vendor_quotations(text)
    assert [q["Vendor Name"] for q in quotations] == ["ABC Traders", "Metro"]
    assert unread == []


def test_one_cell_per_line_with_weeks_and_serial_numbers():
    text = "Vendor Quotations\nVendor\nQuotation (INR)\nDelivery\nPayment Terms\n1\nABC Traders\n2,50,000\n2 weeks\nCash\n"
    quotations, unread = read_vendor_quotations(text)
    assert quotations == [quote("ABC Traders", 250000.0, 14, "Cash")]
    assert unread == []


def test_terms_that_wrap_to_another_line_are_reported():
    _, unread = read_vendor_quotations(HEAD + "ABC Traders 2,50,000 7 days 50% advance and\n50% on delivery")
    assert unread == ["50% on delivery"]


def test_prose_after_the_table_is_not_listed_line_by_line():
    prose = "\n".join(f"Ordinary sentence {n}" for n in range(50))
    text = HEAD + "ABC Traders 2,50,000 7 days Cash\n" + prose + "\nLate Vendor USD 5,000 7 days Cash"
    quotations, unread = read_vendor_quotations(text)
    assert len(quotations) == 1
    assert len(unread) == 3 and "Late Vendor" in unread[-1]


# ---------- project fields and periods ----------

def test_empty_field_does_not_take_the_next_label():
    found = extract_project_information("Project Name:\nProject Code: P-1\nDelivery Location: Pune\n")
    assert found == {"Project Code": "P-1"}


def test_two_fields_on_one_line_are_separated():
    found = extract_project_information("Project Name: Metro Project Code: P-1")
    assert found == {"Project Name": "Metro", "Project Code": "P-1"}


@pytest.mark.parametrize("text, days", [
    ("Within 14 calendar days of purchase order confirmation.", 14), ("2 weeks", 14), ("2 weeks (14 days)", 14),
    ("14", 14), ("14-day delivery", 14), ("1 month", None), ("7-10 days", None), ("10 working days", None),
    ("1.5 weeks", None), ("by 15 January 2027", None), ("0 days", None), ("", None), (None, None),
])
def test_parse_days(text, days):
    assert parse_days(text) == days


# ---------- payment terms and risk flags ----------

@pytest.mark.parametrize("terms", [
    "100% Advance", "Advance 100%", "100 percent advance", "100% payment in advance", "Full payment in advance",
    "Advance payment: 100%", "Payment in advance", "100% upfront", "Full prepayment",
])
def test_full_advance_wording(terms):
    assert is_full_advance(terms)


@pytest.mark.parametrize("terms", [
    "No advance, 100% on delivery", "100% on delivery with 7 days advance notice", "50% advance, 50% on delivery",
    "30 days credit", "", None,
])
def test_not_a_full_advance(terms):
    assert not is_full_advance(terms)


def test_schedule_understands_balance_and_order():
    assert payment_schedule("50% on delivery, 50% advance") == payment_schedule("Advance 50%, balance on delivery")
    assert payment_schedule("Advance 50% Delivery 50%") == payment_schedule("50% advance 50% on delivery")
    assert payment_schedule("50% advance") is None


def areas(quotations, delivery="14 days", terms="50% advance, 50% on delivery", unread=()):
    info = {"Required Delivery Period": delivery, "Payment Terms Requested": terms}
    return [(o["Area"], o["Review priority"]) for o in analyze_procurement_risks(quotations, info, unread)]


def test_matching_quotation_has_no_flags():
    assert areas([quote()]) == []
    assert areas([quote(), quote("Vendor B")]) == []  # equal prices are not a variation


def test_identical_credit_terms_are_not_flagged():
    assert areas([quote(terms="30 Days Credit")], terms="30 days credit.") == []


def test_weeks_are_not_read_as_days():
    assert areas([quote(days=10)], delivery="2 weeks") == []
    assert areas([quote(days=15)], delivery="2 weeks") == [("Delivery commitment", "High")]


def test_unclear_required_period_is_flagged_for_review():
    assert areas([quote()], delivery="1 month") == [("Delivery requirement", "Review")]


def test_same_percentages_on_swapped_milestones_are_flagged():
    requested = "30% advance, 40% on dispatch, 30% after inspection"
    offered = "30% advance, 40% after inspection, 30% on dispatch"
    assert areas([quote(terms=offered)], terms=requested) == [("Payment milestone wording", "Review")]


def test_different_split_is_high_priority():
    assert areas([quote(terms="60% advance, 40% on delivery")]) == [("Payment structure difference", "High")]


def test_unread_lines_reach_the_risk_list_and_report():
    info = {"Required Delivery Period": "14 days", "Payment Terms Requested": "50% advance, 50% on delivery"}
    flags = analyze_procurement_risks([quote()], info, ["odd line"])
    report = generate_procurement_decision_report_pdf(info, [quote()], flags, calculate_procurement_risk_score(flags))
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(report)).pages).split())
    assert "could not be read" in text


# ---------- real PDF files ----------

def test_sample_report_still_gives_the_same_result():
    texts, failed = read_pdf(SAMPLE.read_bytes())
    quotations, unread = read_vendor_quotations("\n".join(texts))
    assert failed == [] and unread == []
    assert [(q["Vendor Name"], q["Quotation Amount (INR)"], q["Delivery Period (Days)"]) for q in quotations] == [
        ("ABC Construction Supplies", 250000.0, 7), ("Pune BuildMart", 265000.0, 5), ("Metro Civil Supplies", 240000.0, 12)]
    flags = analyze_procurement_risks(quotations, extract_project_information("\n".join(texts)))
    assert [f["Area"] for f in flags].count("Payment terms") == 1


def test_table_in_a_generated_pdf():
    buffer = io.BytesIO()
    table = Table([["Vendor Quotations", "", "", ""], ["Vendor", "Quotation (INR)", "Delivery", "Payment Terms"],
                   ["ABC Traders", "2,50,000", "2 weeks", "Cash"], ["Metro", "2,40,000", "12 days", "Cash"]])
    SimpleDocTemplate(buffer).build([table])
    texts, _ = read_pdf(buffer.getvalue())
    assert [q["Delivery Period (Days)"] for q in extract_vendor_quotations("\n".join(texts))] == [14, 12]


@pytest.mark.parametrize("algorithm", ["RC4-128", "AES-256"])
def test_edit_locked_pdf_opens_but_password_protected_pdf_does_not(algorithm):
    data = make_pdf(["Hello"])
    assert "Hello" in read_pdf(lock(data, algorithm=algorithm))[0][0]
    with pytest.raises(ValueError, match="password-protected"):
        read_pdf(lock(data, user="secret", algorithm=algorithm))


@pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.7\n%%EOF", make_pdf(["Hello"])[:300]])
def test_damaged_files_give_a_clear_error(data):
    with pytest.raises(ValueError):
        read_pdf(data)


def test_size_and_page_limits(monkeypatch):
    data = make_pdf(["a"], ["b"])
    monkeypatch.setattr(document_processing, "MAX_PDF_PAGES", 1)
    with pytest.raises(ValueError, match="limit is 1"):
        read_pdf(data)
    monkeypatch.setattr(document_processing, "MAX_PDF_MB", 0)
    with pytest.raises(ValueError, match="upload limit"):
        read_pdf(data)
