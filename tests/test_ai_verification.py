import pytest

from modules.ai_assistant import verify_narrative_claims


CONTEXT = """
Vendor 1: ABC Construction Supplies
Quotation ID: 1
Quotation Amount: INR 250,000.00
Delivery Period: 7 days
Vendor Rating: 4.2
Rating Verification: Pending Verification

Vendor 2: Pune BuildMart
Quotation ID: 2
Quotation Amount: INR 265,000.00
Delivery Period: 5 days
Vendor Rating: 4.5
Rating Verification: Verified

Vendor 3: Metro Civil Supplies
Quotation ID: 3
Quotation Amount: INR 240,000.00
Delivery Period: 12 days
Vendor Rating: 4.0
Rating Verification: Pending Verification
"""


def _check(answer, claim):
    results = verify_narrative_claims(answer, CONTEXT)
    return next(item for item in results if item["claim"] == claim)


def test_correct_lowest_price_vendor_passes():
    result = _check(
        "Metro Civil Supplies is the cheapest vendor.",
        "Lowest-priced vendor",
    )
    assert result["passed"] is True
    assert result["expected"] == "Metro Civil Supplies"


def test_wrong_lowest_price_vendor_fails():
    result = _check(
        "ABC Construction Supplies is the cheapest vendor.",
        "Lowest-priced vendor",
    )
    assert result["passed"] is False


def test_correct_fastest_delivery_vendor_passes():
    result = _check(
        "Pune BuildMart has the fastest delivery.",
        "Fastest delivery",
    )
    assert result["passed"] is True


def test_wrong_fastest_delivery_vendor_fails():
    result = _check(
        "Metro Civil Supplies has the fastest delivery.",
        "Fastest delivery",
    )
    assert result["passed"] is False


def test_correct_slowest_delivery_vendor_passes():
    result = _check(
        "Metro Civil Supplies has the longest delivery period.",
        "Slowest delivery",
    )
    assert result["passed"] is True


def test_correct_highest_price_vendor_passes():
    result = _check(
        "Pune BuildMart is the most expensive vendor.",
        "Highest-priced vendor",
    )
    assert result["passed"] is True


def test_wrong_highest_price_vendor_fails():
    result = _check(
        "Metro Civil Supplies is the most expensive vendor.",
        "Highest-priced vendor",
    )
    assert result["passed"] is False


def test_rating_status_must_match_vendor_and_status():
    results = verify_narrative_claims(
        "Pune BuildMart has a Verified rating.",
        CONTEXT,
    )
    rating_result = next(
        item for item in results
        if item["claim"] == "Pune BuildMart rating verification"
    )
    assert rating_result["passed"] is True


def test_wrong_rating_status_fails():
    results = verify_narrative_claims(
        "Pune BuildMart has a Pending Verification rating.",
        CONTEXT,
    )
    rating_result = next(
        item for item in results
        if item["claim"] == "Pune BuildMart rating verification"
    )
    assert rating_result["passed"] is False


def test_vendor_and_claim_in_separate_sentences_does_not_pass():
    result = _check(
        "Metro Civil Supplies submitted a quotation. ABC Construction Supplies is cheapest.",
        "Lowest-priced vendor",
    )
    assert result["passed"] is False


def test_missing_context_fails_closed():
    results = verify_narrative_claims(
        "Metro Civil Supplies is the cheapest vendor.",
        "No quotation details are available.",
    )
    assert results
    assert all(item["passed"] is False for item in results)
