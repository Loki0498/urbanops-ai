"""Conservative helpers for comparing payment-term wording.

These checks identify explicit percentages and milestone words only; they do
not interpret contract language or determine legal/commercial equivalence.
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
_PERCENT = r"\d{1,3}(?:\.\d+)?\s*(?:%|per\s?cent\b|percent\b)"


def _normalise(value):
    text = re.sub(r"\s+", " ", str(value or "").casefold()).strip()
    text = re.sub(r"\b(?:pre-?payment|prepaid|up-?\s?front)\b", "advance", text)
    # "No advance" and "advance notice" are not advance payments.
    text = re.sub(r"\b(?:no|nil|zero|without(?: any)?)\s+advance(?: payment)?\b", " ", text)
    return re.sub(r"\badvance\s+(?:notice|intimation)\b", " ", text)


def payment_milestones(value):
    """Return explicitly mentioned payment milestone keywords."""
    normalized = _normalise(value)
    return tuple(word for word in _MILESTONES if re.search(r"\b" + word + r"\b", normalized))


def payment_milestones_match(requested, offered):
    """Compare explicit milestone keywords, not the meaning of the terms."""
    return payment_milestones(requested) == payment_milestones(offered)


def payment_schedule(value):
    """Return ((percent, milestones, day counts), ...) or None if it is unclear.

    A schedule is clear only when its parts add up to 100% and every part names
    a milestone. Anything else needs a person to read the original wording.
    """
    text = _normalise(value)
    if re.fullmatch(r"(?:payment )?(?:in )?advance(?: payment)?[.]?", text):
        text = "100% advance"
    text = re.sub(r"\b(?:full|entire|complete)\b(?! and final)", "100%", text)

    pieces = []
    for piece in re.split(r"[;,+&|]|\band\b|\bthen\b", text):
        if len(re.findall(_PERCENT, piece)) > 1:
            starts_with_percent = re.match(r"\s*" + _PERCENT, piece)
            boundary = rf"(?={_PERCENT})" if starts_with_percent else None
            if boundary:
                pieces += re.split(r"(?<![\d.])" + boundary, piece)
            else:
                pieces += re.findall(rf".*?{_PERCENT}", piece)
        else:
            pieces.append(piece)

    parts = []
    for piece in pieces:
        percent = re.search(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|per)", piece)
        words = set(payment_milestones(piece))
        days = {int(n) for n in re.findall(r"(\d+)\s*days?\b", piece)}
        if percent:
            parts.append([float(percent.group(1)), words, days])
        elif re.search(r"\b(?:balance|remaining|remainder|rest)\b", piece) and parts:
            parts.append([100 - sum(part[0] for part in parts), words, days])
        elif parts:
            parts[-1][1] |= words
            parts[-1][2] |= days

    parts = [part for part in parts if part[0] != 0]
    if not parts or sum(part[0] for part in parts) != 100 or not all(part[1] for part in parts):
        return None
    return tuple(sorted(
        (percent, tuple(sorted(words)), tuple(sorted(days)))
        for percent, words, days in parts
    ))


def is_full_advance(value):
    """True when the terms clearly ask for 100% before delivery."""
    schedule = payment_schedule(value)
    return bool(schedule) and all(words == ("advance",) for _, words, _ in schedule)
