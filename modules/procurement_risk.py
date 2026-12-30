"""Rule-based procurement risk scoring."""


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
