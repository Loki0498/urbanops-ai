"""False AI claims that earlier versions accepted, and true ones they rejected."""
import pytest

from modules.verification import run_all_checks, verify_narrative_claims, verify_numerical_claims

CONTEXT = """
Vendor 1: Metro Civil Supplies
Quotation ID: 3
Quotation Amount: INR 240,000.00
Delivery Period: 12 days
Payment Terms: 100% Advance
Vendor Rating: 4.5
Rating Verification: Pending Verification

Vendor 2: ABC Construction Supplies
Quotation ID: 1
Quotation Amount: INR 250,000.00
Delivery Period: 7 days
Payment Terms: 50% Advance, 50% on Delivery
Vendor Rating: 4.2
Rating Verification: Verified

Vendor 3: Pune BuildMart
Quotation ID: 2
Quotation Amount: INR 265,000.00
Delivery Period: 5 days
Payment Terms: 30 Days Credit
Vendor Rating: 4.0
Rating Verification: Not recorded
"""

STRUCTURED = """
Quotation ID: 3 | Amount: 240000 | Delivery Days: 12 | Payment Terms: 100% Advance

Quotation ID: 1 | Amount: 250000 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery

- **Quotation ID: 2** | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 30 Days Credit
"""


def detected(answer):
    rows = verify_narrative_claims(answer, CONTEXT) + verify_numerical_claims(answer, CONTEXT)
    return [row for row in rows if "statement" in row or "AI stated" in row]


@pytest.mark.parametrize("claim", [
    "Metro Civil Supplies is not the cheapest vendor.",
    "Pune BuildMart offers the lowest quotation.",
    "Pune BuildMart submitted the lowest bid.",
    "Metro Civil Supplies has the shortest delivery.",
    "The cheapest vendor is easy to identify.",
    "Pune BuildMart is the highest-rated vendor.",
    "ABC Construction Supplies has a Not Verified rating.",
    "ABC Construction Supplies is not verified.",
    "ABC Construction Supplies isn't verified.",
    "Metro Civil Supplies is Verified, while ABC Construction Supplies is Pending Verification.",
    "Metro Civil Supplies is Verified and ABC Construction Supplies is Pending Verification.",
    "Pune BuildMart is Verified.",
    "ABC Construction Supplies quoted Rs. 999,999.",
    "ABC Construction Supplies quoted 999,999 rupees.",
    "ABC Construction Supplies quoted ₹3.5 lakh.",
    "ABC Construction Supplies quoted INR 240,000 and Metro Civil Supplies quoted INR 250,000.",
    "| ABC Construction Supplies | 999,999 | 7 days |",
    "| ABC Construction Supplies | 250,000 | 9 days |",
    "Choosing the lowest-cost option from Metro Civil Supplies saves INR 90,000.",
    "This approach saves INR 90,000.",
    "Metro Civil Supplies can start in 2 weeks.",
    "Metro Civil Supplies is rated 4.9.",
    "ABC Construction Supplies quoted INR 250,000 [Quotation ID: 3].",
    "ABC Construction Supplies quoted INR 250,000 [Quotation IDs: 1, 3].",
    "Pune BuildMart is cheaper than Metro Civil Supplies.",
    "Pune BuildMart is faster and cheaper than Metro Civil Supplies.",
    "Metro Civil Supplies is faster than Pune BuildMart.",
    "Metro Civil Supplies is not cheaper than Pune BuildMart.",
    "ABC Construction Supplies is cheaper than all other vendors.",
    "Pune BuildMart is higher rated than Metro Civil Supplies.",
    "Pune BuildMart requires 100% advance.",
    "ABC Construction Supplies requires full payment in advance.",
    "Metro Civil Supplies does not require 100% advance.",
    "Metro Civil Supplies offers 30 days credit.",
    "Pune BuildMart offers 45 days credit.",
    "| Pune BuildMart | 100% Advance |",
    "Metro: INR 265,000.",
    "Compared with Metro Civil Supplies, Pune BuildMart is cheaper.",
    "Compared with Metro Civil Supplies, the cheapest is Pune BuildMart.",
    "Pune BuildMart has the best price.",
    "Pune BuildMart is the lowest, INR 25,000 lower than Metro Civil Supplies.",
    "Metro Civil Supplies is the cheapest but the fastest.",
    "Metro quoted INR 265,000.",
    "Metro's delivery takes 5 days.",
    "Metro Civil Supplies quoted 2.65 lakh.",
    "Metro Civil Supplies will deliver within twelve weeks.",
])
def test_false_or_unsupported_claim_is_flagged(claim):
    rows = detected(claim)
    assert rows, "the claim was not noticed at all"
    assert not all(row["passed"] for row in rows)


@pytest.mark.parametrize("claim", [
    "**Metro Civil Supplies** is the **lowest-priced** vendor at INR 240,000 [Quotation ID: 3].",
    "Metro Civil Supplies is the cheapest, while Pune BuildMart is the most expensive.",
    "ABC Construction Supplies is not the cheapest vendor.",
    "ABC Construction Supplies quoted ₹2.5 lakh.",
    "ABC Construction Supplies quoted Rs. 2,50,000.",
    "Pune BuildMart costs INR 25,000 more than Metro Civil Supplies.",
    "Metro Civil Supplies is INR 10,000 cheaper than ABC Construction Supplies.",
    "Metro Civil Supplies has a rating of 4.5/5.",
    "Metro Civil Supplies is Pending Verification.",
    "Metro Civil Supplies has not been verified.",
    "ABC Construction Supplies has a Verified rating.",
    "Metro Civil Supplies is cheaper than Pune BuildMart.",
    "Pune BuildMart is faster than Metro Civil Supplies.",
    "Pune BuildMart is not cheaper than Metro.",
    "Metro Civil Supplies is cheaper than all other vendors.",
    "Metro Civil Supplies requires 100% advance.",
    "ABC Construction Supplies requires 50% advance and the balance on delivery.",
    "Pune BuildMart does not require 100% advance.",
    "Pune BuildMart offers 30 days credit.",
    "Metro quoted INR 240,000.",
    "Metro is the cheapest.",
    "Compared with Pune BuildMart, Metro Civil Supplies is cheaper.",
    "Metro Civil Supplies is the lowest, INR 10,000 lower than ABC Construction Supplies.",
    "Pune BuildMart is the fastest at 5 days but the most expensive at INR 265,000.",
    "Metro Civil Supplies quoted 2.4 lakh.",
    "ABC Construction Supplies delivers in seven days.",
    "ABC Construction Supplies delivers in 1 week.",
])
def test_true_claim_passes(claim):
    rows = detected(claim)
    assert rows
    assert all(row["passed"] for row in rows), rows


@pytest.mark.parametrize("text", [
    "The rating of Metro Civil Supplies should be verified before any order.",
    "Negotiate with Metro Civil Supplies for a 50% advance.",
    "The site in Pune needs 500 bags of cement.",
    "Metro Civil Supplies received a rating from the project team.",
])
def test_advice_is_not_treated_as_a_claim(text):
    assert detected(text) == []


def test_vendor_name_inside_a_longer_name_is_not_confused():
    context = CONTEXT.replace("Pune BuildMart", "Metro Civil")
    rows = verify_narrative_claims("Metro Civil Supplies is the cheapest vendor.", context)
    assert rows[0]["passed"] is True
    rows = verify_narrative_claims("Metro Civil is the cheapest vendor.", context)
    assert rows[0]["passed"] is False


def test_ranking_is_not_verified_when_a_delivery_period_is_missing():
    context = CONTEXT.replace("Delivery Period: 5 days", "Delivery Period: Not recorded")
    rows = verify_narrative_claims("ABC Construction Supplies has the fastest delivery.", context)
    assert rows[0]["passed"] is False


def test_repeated_structured_line_cannot_hide_a_wrong_value():
    wrong_first = STRUCTURED.replace("Amount: 240000 ", "Amount: 1 ") + STRUCTURED
    row = next(r for r in run_all_checks(wrong_first, CONTEXT)["facts"] if r["quotation_id"] == "3")
    assert row["amount_match"] is False


def test_all_checks_pass_for_a_correct_answer_and_fail_for_a_swapped_one():
    answer = ("Metro Civil Supplies is the lowest-priced vendor at INR 240,000 [Quotation ID: 3].\n"
              + STRUCTURED)
    assert run_all_checks(answer, CONTEXT)["passed"] is True
    swapped = answer.replace("Metro Civil Supplies is", "Pune BuildMart is")
    assert run_all_checks(swapped, CONTEXT)["passed"] is False


@pytest.mark.parametrize("answer", ["", None, "No figures here.", "[Quotation ID: 99]"])
def test_nothing_to_verify_never_passes(answer):
    assert run_all_checks(answer, CONTEXT)["passed"] is False


def test_realistic_correct_answer_passes_every_check():
    answer = """## 1. Direct answer
Metro Civil Supplies is the lowest-priced vendor at ₹2,40,000 [Quotation ID: 3], INR 10,000 lower than ABC Construction Supplies [Quotation ID: 1].

## 2. Comparison
- ABC Construction Supplies quoted INR 250,000 with delivery in 7 days [Quotation ID: 1].
- Pune BuildMart is the fastest at 5 days but the most expensive at INR 265,000 [Quotation ID: 2].
| Vendor | Amount | Delivery | Terms |
|---|---|---|---|
| Metro Civil Supplies | 240,000 | 12 days | 100% Advance |

## 3. Risks
Metro Civil Supplies requires 100% advance, so consider a bank guarantee.
""" + STRUCTURED
    result = run_all_checks(answer, CONTEXT)
    assert result["passed"] is True, result
