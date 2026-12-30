"""Two answers Gemini really gave about the fictional sample records.

One is fully correct and must not raise a false alarm. The other contains one
false claim, which must be the only thing reported.
"""
from pathlib import Path

import pytest

from modules.procurement_data import get_rfq_context
from modules.verification import failed_claims, run_all_checks
from tests.test_ai_assistant import FALSE, ask, gemini  # noqa: F401 (pytest fixture)
from utils.sample_data import load_sample_data

ANSWERS = Path(__file__).parent / "gemini_answers"


def check(answer):
    load_sample_data()
    return run_all_checks(answer, get_rfq_context(1))


def read(name):
    return (ANSWERS / name).read_text(encoding="utf-8")


def test_correct_real_answer_passes():
    checks = check(read("correct_answer.md"))
    assert checks["passed"], failed_claims(checks)


def test_only_the_false_claim_is_reported():
    problems = failed_claims(check(read("one_wrong_claim.md")))
    assert len(problems) == 1, problems
    assert problems[0].startswith("ABC Construction Supplies offers the fastest delivery")
    assert "Pune BuildMart" in problems[0]


def test_answer_passes_once_the_false_claim_is_corrected():
    text = read("one_wrong_claim.md").replace(
        "ABC Construction Supplies offers the fastest delivery and a verified", "ABC Construction Supplies has a verified")
    checks = check(text)
    assert checks["passed"], failed_claims(checks)


@pytest.mark.parametrize("old, new", [
    ("Pune BuildMart is the fastest at 5 days", "Metro Civil Supplies is the fastest at 5 days"),
    ("exceeding Metro Civil Supplies [Quotation ID: 3] by INR 25,000.00", "exceeding Metro Civil Supplies [Quotation ID: 3] by INR 35,000.00"),
    ("which is INR 10,000.00 lower than ABC", "which is INR 12,000.00 lower than ABC"),
    ("Pune BuildMart holds a 4.0 rating", "Pune BuildMart holds a 4.8 rating"),
    ("a delivery period of 12 days [", "a delivery period of 9 days ["),
])
def test_changed_facts_in_a_real_answer_are_caught(old, new):
    text = read("one_wrong_claim.md")
    assert old in text
    assert len(failed_claims(check(text.replace(old, new, 1)))) >= 2


@pytest.mark.parametrize("claim", [
    "Should we choose Pune BuildMart, the cheapest vendor?", "Is the cheapest vendor, Pune BuildMart, acceptable?",
    "Should we choose Metro Civil Supplies because it is verified?",
])
def test_false_facts_inside_a_question_are_still_caught(claim):
    assert not all(row["passed"] for row in check(claim)["narrative"] if "statement" in row)


def test_page_lists_the_exact_problem(gemini, open_page):  # noqa: F811
    load_sample_data()
    gemini(FALSE)
    app = ask(open_page)
    assert any("Pune BuildMart is the cheapest" in m.value and "Records: Metro Civil Supplies" in m.value for m in app.markdown)
