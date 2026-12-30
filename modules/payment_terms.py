"""Conservative helpers for comparing payment-term wording.

These checks identify explicit milestone words only; they do not interpret
contract language or determine legal/commercial equivalence.
"""
import re


_MILESTONES = (
    "advance",
    "inspection",
    "delivery",
    "dispatch",
    "receipt",
    "credit",
)


def payment_milestones(value):
    """Return explicitly mentioned payment milestone keywords."""
    normalized = re.sub(r"\s+", " ", str(value or "").casefold())
    return tuple(word for word in _MILESTONES if re.search(r"\b" + word + r"\b", normalized))


def payment_milestones_match(requested, offered):
    """Compare explicit milestone keywords, not the meaning of the terms."""
    return payment_milestones(requested) == payment_milestones(offered)
