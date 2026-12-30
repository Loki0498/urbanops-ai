import pytest

from modules.procurement_risk import calculate_procurement_risk_score


def flag(priority):
    return {"Review priority": priority}


def test_no_flags_has_zero_low_score():
    result = calculate_procurement_risk_score([])
    assert result["score"] == 0
    assert result["level"] == "Low"
    assert result["high_count"] == 0
    assert result["review_count"] == 0


@pytest.mark.parametrize(
    ("observations", "score", "level"),
    [
        ([flag("Review")], 10, "Low"),
        ([flag("Review"), flag("Review")], 20, "Medium"),
        ([flag("High")], 30, "Medium"),
        ([flag("High"), flag("High")], 60, "High"),
    ],
)
def test_priority_weights_and_levels(observations, score, level):
    result = calculate_procurement_risk_score(observations)
    assert result["score"] == score
    assert result["level"] == level


def test_score_is_capped_at_100():
    result = calculate_procurement_risk_score([flag("High")] * 5)
    assert result["score"] == 100
    assert result["level"] == "High"


def test_unknown_or_malformed_observations_are_ignored():
    result = calculate_procurement_risk_score(
        [flag("Unknown"), {}, None, "High", flag("Review")]
    )
    assert result["score"] == 10
    assert result["high_count"] == 0
    assert result["review_count"] == 1


def test_none_observations_are_treated_as_empty():
    assert calculate_procurement_risk_score(None)["score"] == 0


def test_multiple_flags_are_counted_independently():
    result = calculate_procurement_risk_score([flag("High"), flag("High")])
    assert result["high_count"] == 2
    assert result["score"] == 60
