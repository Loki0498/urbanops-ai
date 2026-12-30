from modules.pdf_extraction import extract_vendor_quotations


def test_extracts_row_based_quotation_with_numbered_heading():
    text = """5. Illustrative Vendor Quotations
Vendor A INR 250,000 7 days 50% Advance, 50% on Delivery
6. Risks and Action Items
Do not parse this Vendor B INR 100 1 day text.
"""
    result = extract_vendor_quotations(text)
    assert result == [{
        "Vendor Name": "Vendor A",
        "Quotation Amount (INR)": 250000.0,
        "Delivery Period (Days)": 7,
        "Payment Terms": "50% Advance, 50% on Delivery",
    }]


def test_heading_match_is_case_and_whitespace_insensitive():
    text = """VENDOR
QUOTATIONS
Vendor B
INR 125,500
12 days
30% advance; 70% after inspection
Risks and Action Items
"""
    result = extract_vendor_quotations(text)
    assert len(result) == 1
    assert result[0]["Vendor Name"] == "Vendor B"
    assert result[0]["Quotation Amount (INR)"] == 125500.0
    assert result[0]["Delivery Period (Days)"] == 12


def test_next_numbered_section_ends_quotation_extraction():
    text = """Vendor Quotations
Vendor C INR 80,000 4 days 100% advance
7. Other Information
Vendor D INR 50,000 2 days 100% advance
"""
    result = extract_vendor_quotations(text)
    assert [item["Vendor Name"] for item in result] == ["Vendor C"]


def test_missing_quotation_heading_returns_empty_list():
    assert extract_vendor_quotations(
        "Vendor A INR 10,000 3 days Cash"
    ) == []


def test_invalid_zero_amount_or_delivery_is_ignored():
    text = """Vendor Quotations
Vendor A INR 0 3 days Cash
Vendor B INR 10,000 0 days Cash
"""
    assert extract_vendor_quotations(text) == []
