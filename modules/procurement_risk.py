"""Rule-based procurement review flags and scoring."""
import re

from modules.document_processing import parse_days
from modules.payment_terms import is_full_advance, payment_schedule


def _flag(area, observation, priority, reason):
    return {
        "Area": area,
        "Observation": observation,
        "Review priority": priority,
        "Why it matters": reason,
    }


def _same_wording(first, second):
    return re.sub(r"[\W_]+", " ", first).casefold().split() == re.sub(r"[\W_]+", " ", second).casefold().split()


def _payment_flag(vendor, requested, offered):
    """Compare offered terms with the RFQ. Return a flag, or None if they agree."""
    if is_full_advance(offered):
        return _flag(
            "Payment terms", f"{vendor} appears to request 100% advance payment.", "High",
            "Review payment exposure, inspection rights, vendor due diligence "
            "and contractual safeguards.",
        )
    if not requested or _same_wording(requested, offered):
        return None

    asked, given = payment_schedule(requested), payment_schedule(offered)
    if asked is None or given is None:
        return _flag(
            "Payment terms — manual comparison",
            f"Payment terms for {vendor} could not be compared reliably. "
            f"Requested: {requested} Offered: {offered}", "Review",
            "Check the original RFQ and quotation; shorthand such as '50-50' "
            "needs human interpretation.",
        )
    if asked == given:
        return None

    def shares(schedule):
        advance = sum(percent for percent, words, _ in schedule if "advance" in words)
        return advance, [percent for percent, _, _ in schedule]

    if shares(asked) != shares(given):
        return _flag(
            "Payment structure difference",
            f"{vendor}'s payment split differs from the RFQ. "
            f"Requested: {requested} Offered: {offered}", "High",
            "Confirm the advance amount and milestone-wise payment allocation "
            "before accepting the quotation.",
        )
    return _flag(
        "Payment milestone wording",
        f"{vendor}'s payment terms use different milestones or periods from "
        f"the RFQ. Requested: {requested} Offered: {offered}", "Review",
        "Matching percentages alone do not establish matching payment "
        "conditions. Compare the actual payment triggers.",
    )


def analyze_procurement_risks(vendor_quotations, extracted_information, unread_lines=()):
    """Generate transparent rule-based review flags; not procurement decisions."""
    if not vendor_quotations:
        return []

    observations = []
    if unread_lines:
        observations.append(_flag(
            "Incomplete reading",
            f"{len(unread_lines)} line(s) of the quotation section could not be "
            "read and are not part of this analysis.", "Review",
            "A missing quotation or cut-off terms could change the comparison.",
        ))

    amounts = [item["Quotation Amount (INR)"] for item in vendor_quotations]
    lowest, highest = min(amounts), max(amounts)
    if highest > lowest > 0:
        observations.append(_flag(
            "Price variation",
            f"Quotation values range from ₹{lowest:,.0f} to ₹{highest:,.0f}; "
            f"the difference is ₹{highest - lowest:,.0f} "
            f"({(highest - lowest) / lowest * 100:.1f}% above the lowest quotation).",
            "Review",
            "Confirm identical specifications, quantities, taxes, delivery scope "
            "and quality before comparing prices.",
        ))

    required_text = extracted_information.get("Required Delivery Period", "")
    required_days = parse_days(required_text)
    requested_terms = extracted_information.get("Payment Terms Requested", "")

    for item in vendor_quotations:
        vendor, days = item["Vendor Name"], item["Delivery Period (Days)"]
        if required_days is not None and days > required_days:
            observations.append(_flag(
                "Delivery commitment",
                f"{vendor} offers {days} days, exceeding the stated requirement "
                f"of {required_days} days.", "High",
                "Confirm whether the longer delivery period is acceptable for "
                "the project schedule.",
            ))
        payment = _payment_flag(vendor, requested_terms, item["Payment Terms"])
        if payment:
            observations.append(payment)

    if required_days is None:
        observations.append(_flag(
            "Delivery requirement",
            f"The required delivery period '{required_text}' is not a clear number of days."
            if required_text else "Required delivery period could not be extracted.",
            "Review", "Check the original RFQ before assessing delivery compliance.",
        ))
    if not requested_terms:
        observations.append(_flag(
            "Requested payment terms", "Requested payment terms could not be extracted.",
            "Review", "Check the original RFQ before assessing vendor payment terms.",
        ))
    return observations


def calculate_procurement_risk_score(observations):
    """Score recognized review flags; this is not a probability or loss estimate.

    High-priority flags add 30 points; Review flags add 10 points.
    The total is capped at 100. Each observation is counted independently,
    including multiple observations about the same vendor or issue.
    """
    if observations is None:
        observations = ()

    high_count = 0
    review_count = 0
    for item in observations:
        if not isinstance(item, dict):
            continue
        priority = item.get("Review priority")
        if priority == "High":
            high_count += 1
        elif priority == "Review":
            review_count += 1

    score = min(100, high_count * 30 + review_count * 10)

    if score >= 50:
        level = "High"
        explanation = (
            "Several significant issues or a combination of high-priority and "
            "review flags need attention before proceeding."
        )
    elif score >= 20:
        level = "Medium"
        explanation = (
            "Some commercial or delivery points need clarification before a decision."
        )
    else:
        level = "Low"
        explanation = (
            "Few rule-based flags were identified. This does not mean the "
            "procurement is fully verified or risk-free."
        )

    return {
        "score": score,
        "level": level,
        "high_count": high_count,
        "review_count": review_count,
        "explanation": explanation,
    }
