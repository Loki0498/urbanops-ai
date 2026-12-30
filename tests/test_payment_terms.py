from modules.payment_terms import payment_milestones, payment_milestones_match


def test_milestones_are_normalized_and_ordered():
    assert payment_milestones("50% ADVANCE, 50% on delivery") == (
        "advance", "delivery"
    )


def test_matching_explicit_milestones_match():
    assert payment_milestones_match(
        "30% advance, 70% on delivery",
        "30 percent advance; 70% on delivery",
    )


def test_different_triggers_do_not_match_even_with_same_percentages():
    assert not payment_milestones_match(
        "30% advance, 70% on delivery",
        "30% advance, 70% after inspection",
    )


def test_missing_milestone_word_is_not_assumed_equivalent():
    assert not payment_milestones_match(
        "50% advance, 50% on delivery",
        "50% advance, 50% balance",
    )


def test_empty_terms_are_equal_but_not_interpreted():
    assert payment_milestones_match("", "")
    assert payment_milestones(None) == ()
