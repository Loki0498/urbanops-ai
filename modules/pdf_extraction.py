"""Conservative extraction of vendor quotations from PDF text.

Only rows with one clear rupee amount and one clear delivery period are read.
Every other line of a quotation section is returned as "unread", so the user
is told about it instead of the row silently disappearing.
"""
import re

from modules.document_processing import parse_days

_HEADING = re.compile(
    r"(?:(?:illustrative|received|summary of|comparison of|list of) )*"
    r"(?:(?:vendor|supplier)s?'? (?:quotations?|quotes?|bids?)|quotations? received)"
    r"(?: (?:received|summary|comparison|table|details|continued|\(continued\)))*"
)
_END = re.compile(
    r"(?:risks?(?: and action items| analysis| assessment)?|action items|notes?|"
    r"terms and conditions|recommendations?|conclusion|end of .*)"
)
_HEADER_WORDS = re.compile(
    r"\b(?:vendors?|suppliers?|names?|fictional|quotations?|quoted|quotes?|amounts?|price|total|value|"
    r"inr|rs|delivery|period|time|days|payment|terms|in|sr|no|serial|sl|s|rating|"
    r"quantity|qty|units?|rate)\b|[₹#().:/|\s-]", re.IGNORECASE
)
_FOREIGN = re.compile(
    r"\b(?:usd|eur|gbp|aed|aud|cad|sgd|jpy|cny|chf|sar|dollars?|euros?|pounds?)\b|[$€£¥]", re.IGNORECASE
)
_SCALED = re.compile(r"\b(?:lakhs?|lacs?|crores?|thousands?|millions?)\b|'000", re.IGNORECASE)
_CURRENCY = r"(?:₹|\brs\b\.?|\binr\b)"
_AMOUNT = r"(?:\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?:\.\d{1,2})?"
_ROW = re.compile(
    rf"(?P<vendor>.*?[^\W\d_].*?)\s+(?P<currency>{_CURRENCY}\s*)?(?P<amount>{_AMOUNT})(?:/-)?\s+"
    r"(?P<days>\d{1,3}(?:\s*(?:calendar\s+)?(?:days?|weeks?)\b)?)\s+(?P<terms>\S.*)", re.IGNORECASE
)
_AMOUNT_CELL = re.compile(rf"(?P<currency>{_CURRENCY}\s*)?(?P<amount>{_AMOUNT})(?:/-)?", re.IGNORECASE)
_DAYS_CELL = re.compile(r"\d{1,3}(?:\s*(?:calendar\s+)?(?:days?|weeks?))?", re.IGNORECASE)
_NUMBERED = re.compile(r"\d+(?:\.\d+)*[.)]\s+")
_PAGE_MARKER = re.compile(r"-+ Page \d+ -+|Page \d+(?: of \d+)?", re.IGNORECASE)
_MAX_LINE = 400


def _heading_text(line):
    return _NUMBERED.sub("", line, count=1).casefold().strip(" :")


def _is_table_header(line):
    return not re.search(r"\d", line) and not _HEADER_WORDS.sub("", line)


def _sections(text):
    """Yield the lines below every quotation heading, including repeated ones."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in str(text or "").splitlines()]
    lines = [line for line in lines if line and not _PAGE_MARKER.fullmatch(line)]
    section = None
    index = 0
    while index < len(lines):
        heading = _heading_text(lines[index])
        following = _heading_text(lines[index + 1]) if index + 1 < len(lines) else ""
        size = 1 if _HEADING.fullmatch(heading) else 0
        if not size and heading in {"vendor", "supplier"} and following in {"quotation", "quotations", "quotes"}:
            size = 2
        if size:
            if section:
                yield section
            section = []
            index += size
            continue
        if section is not None:
            section.append(lines[index])
        index += 1
    if section:
        yield section


def _quotation(vendor, currency, amount_text, days_text, terms, header):
    """Return a quotation, or None when any part of it is open to doubt."""
    amount = float(amount_text.replace(",", ""))
    if days_text.strip().isdigit() and "days" not in header:
        return None
    days = parse_days(days_text)
    if not days or amount <= 0:
        return None
    if not currency and not re.search(_CURRENCY, header, re.IGNORECASE) and amount < 1000:
        return None
    # A bare number left on the vendor's name is a quantity, rate or tax column.
    if re.search(_CURRENCY, vendor, re.IGNORECASE) or (not currency and re.search(r"(?:^|\s)[\d,.]{2,}$", vendor)):
        return None
    return {
        "Vendor Name": vendor.strip(),
        "Quotation Amount (INR)": amount,
        "Delivery Period (Days)": days,
        "Payment Terms": terms.strip(),
    }


def _read_section(lines):
    quotations, unread = [], []
    header_lines = []
    for line in lines:
        if re.search(r"\d{3}", line):
            break
        header_lines.append(line)
    header = " ".join(header_lines).casefold()
    unusable = _FOREIGN.search(header) or _SCALED.search(header)
    numbered_column = re.search(r"\b(?:sr|sl|s\.? ?no|serial)\b|#", header)

    after_last_row = 0  # How many unread lines existed when the last row was read.
    index = 0
    while index < len(lines):
        line = lines[index]
        if _is_table_header(line):
            index += 1
            continue
        if _END.fullmatch(_heading_text(line)):
            break

        name = _NUMBERED.sub("", line, count=1)
        if numbered_column:
            name = re.sub(r"^\d{1,3}\s+(?=\D)", "", name)
        usable = not (unusable or _FOREIGN.search(line) or _SCALED.search(line) or len(line) > _MAX_LINE)

        # One table cell per line.
        cells = lines[index + 1:index + 4]
        if len(cells) == 3 and re.search(r"[^\W\d_]", name):
            amount, days = _AMOUNT_CELL.fullmatch(cells[0]), _DAYS_CELL.fullmatch(cells[1])
            if amount and days and not _is_table_header(cells[2]):
                found = usable and _quotation(
                    name, amount["currency"], amount["amount"], cells[1], cells[2], header
                )
                if found:
                    quotations.append(found)
                    after_last_row = len(unread)
                else:
                    unread.append(" | ".join([line, *cells]))
                index += 4
                continue

        row = _ROW.fullmatch(name) if usable else None
        found = row and _quotation(
            row["vendor"], row["currency"], row["amount"], row["days"], row["terms"], header
        )
        if found:
            quotations.append(found)
            after_last_row = len(unread)
        elif _NUMBERED.match(line) and not re.search(r"\d{3}|\bdays?\b|\bweeks?\b|\bmonths?\b", name.casefold()):
            break  # The next numbered heading of the document.
        elif not re.fullmatch(r"\d{1,3}[.)]?", line):
            unread.append(line)
        index += 1

    # Text after the table is usually ordinary prose. Keep the first two lines
    # (wrapped payment terms) and anything that still looks like a quotation.
    trailing = unread[after_last_row:]
    unread = unread[:after_last_row] + trailing[:2] + [
        line for line in trailing[2:]
        if re.search(r"\d{3}.*\b(?:days?|weeks?|months?)\b", line, re.IGNORECASE)
    ]
    return quotations, unread


def read_vendor_quotations(text):
    """Return (quotations, lines of the quotation sections that were not read)."""
    quotations, unread = [], []
    for section in _sections(text):
        found, missed = _read_section(section)
        quotations += [item for item in found if item not in quotations]
        unread += missed
    return quotations, unread


def extract_vendor_quotations(text):
    """Return only the quotations that could be read with confidence."""
    return read_vendor_quotations(text)[0]
