from modules.verification import (
    verify_narrative_claims,
    verify_numerical_claims,
    verify_quotation_facts,
)

CONTEXT = """
Vendor 1: ABC Construction Supplies
Quotation ID: 11
Quotation Amount: INR 250,000.00
Delivery Period: 7 days
Payment Terms: 50% Advance, 50% on Delivery
Vendor Rating: 4.2
Rating Verification: Pending Verification

Vendor 2: Pune BuildMart
Quotation ID: 12
Quotation Amount: INR 250,000.00
Delivery Period: 5 days
Payment Terms: 30 Days Credit
Vendor Rating: 4.5
Rating Verification: Verified

Vendor 3: Metro Civil
Quotation ID: 13
Quotation Amount: INR 275,000.00
Delivery Period: 9 days
Payment Terms: 100% Advance
Vendor Rating: 3.9
Rating Verification: Not recorded
"""


def test_tied_lowest_price_accepts_either_vendor():
    result = verify_narrative_claims(
        "ABC Construction Supplies is the cheapest vendor.",
        CONTEXT,
    )
    assert result[0]["passed"] is True


def test_wrong_tied_lowest_price_vendor_is_rejected():
    result = verify_narrative_claims(
        "Metro Civil is the cheapest vendor.",
        CONTEXT,
    )
    assert result[0]["passed"] is False


def test_fastest_delivery_claim():
    result = verify_narrative_claims(
        "Pune BuildMart has the fastest delivery.",
        CONTEXT,
    )
    assert result[0]["passed"] is True


def test_unrelated_vendor_rating_status_is_not_passed():
    result = verify_narrative_claims(
        "ABC Construction Supplies has a Verified rating.",
        CONTEXT,
    )
    assert result[0]["passed"] is False


def test_correct_vendor_rating_status():
    result = verify_narrative_claims(
        "Pune BuildMart rating verification is Verified.",
        CONTEXT,
    )
    assert result[0]["passed"] is True


def test_vendor_linked_price_and_delivery_are_checked():
    result = verify_numerical_claims(
        "Pune BuildMart quoted INR 250,000.00 with delivery in 5 days.",
        CONTEXT,
    )
    assert len(result) == 2
    assert all(item["passed"] for item in result)


def test_wrong_vendor_linked_price_is_rejected():
    result = verify_numerical_claims(
        "Metro Civil quoted INR 250,000.00.",
        CONTEXT,
    )
    assert result[0]["passed"] is False


def test_structured_quotation_data_matches():
    answer = (
        "Quotation ID: 11 | Amount: 250000.00 | Delivery Days: 7 | "
        "Payment Terms: 50% Advance, 50% on Delivery\n\n"
        "Quotation ID: 12 | Amount: 250000.00 | Delivery Days: 5 | "
        "Payment Terms: 30 Days Credit\n\n"
        "Quotation ID: 13 | Amount: 275000.00 | Delivery Days: 9 | "
        "Payment Terms: 100% Advance"
    )
    result = verify_quotation_facts(answer, CONTEXT)
    assert len(result) == 3
    assert all(item["overall_match"] for item in result)


def test_structured_quotation_duplicate_is_flagged():
    answer = (
        "Quotation ID: 11 | Amount: 250000 | Delivery Days: 7 | "
        "Payment Terms: 50% Advance, 50% on Delivery\n"
        "Quotation ID: 11 | Amount: 250000 | Delivery Days: 7 | "
        "Payment Terms: 50% Advance, 50% on Delivery"
    )
    result = verify_quotation_facts(answer, CONTEXT)
    assert any(item.get("status", "").startswith("Duplicate") for item in result)


def test_missing_structured_quotation_is_flagged():
    answer = (
        "Quotation ID: 11 | Amount: 250000 | Delivery Days: 7 | "
        "Payment Terms: 50% Advance, 50% on Delivery"
    )
    result = verify_quotation_facts(answer, CONTEXT)
    assert any(item.get("status") == "Missing from AI response" for item in result)
