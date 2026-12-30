"""Conservative extraction of vendor quotations from PDF text."""
import re


def _quotation_section(text):
    lines = str(text or "").splitlines()
    start = None
    for index, line in enumerate(lines):
        heading = re.sub(r"\s+", " ", line).strip().casefold()
        heading = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", heading)
        next_line = re.sub(r"\s+", " ", lines[index + 1]).strip().casefold() if index + 1 < len(lines) else ""
        combined_heading = f"{heading} {next_line}".strip()
        if heading in {"illustrative vendor quotations", "vendor quotations", "vendor quotation"}:
            start = index + 1
            break
        if combined_heading in {"vendor quotations", "vendor quotation"}:
            start = index + 2
            break
    if start is None:
        return []
    end = len(lines)
    for index in range(start, len(lines)):
        heading = re.sub(r"\s+", " ", lines[index]).strip().casefold()
        if re.match(r"^\d+(?:\.\d+)*[.)]?\s+", heading):
            end = index
            break
        if heading in {"risks and action items", "risks", "action items"}:
            end = index
            break
    return [re.sub(r"\s+", " ", line).strip() for line in lines[start:end] if line.strip()]


def extract_vendor_quotations(text):
    """Extract row-based or one-cell-per-line quotations from a named section.

    PDF table extraction order varies. Only clear numeric patterns are accepted;
    ambiguous layouts are left for manual review rather than guessed.
    """
    lines = _quotation_section(text)
    quotations = []
    row_pattern = re.compile(
        r"^(.+?)\s+(?:(?:₹|Rs\.?|INR)\s*)?"
        r"((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?)"
        r"\s+(\d+)\s*(?:days?)?\s+(.+)$", re.IGNORECASE
    )
    amount_pattern = re.compile(
        r"^(?:(?:₹|Rs\.?|INR)\s*)?"
        r"((?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?)$",
        re.IGNORECASE
    )
    delivery_pattern = re.compile(r"^(\d+)\s*(?:days?|d)?$", re.IGNORECASE)
    ignored = {
        "vendor", "vendor (fictional)", "quotation (inr)",
        "quotation amount (inr)", "delivery", "delivery period", "payment terms"
    }
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.casefold() in ignored:
            i += 1
            continue
        row = row_pattern.match(line)
        if row:
            vendor, amount_text, days_text, terms = row.groups()
            amount, days = float(amount_text.replace(",", "")), int(days_text)
            if vendor.strip() and amount > 0 and days > 0:
                quotations.append({
                    "Vendor Name": vendor.strip(),
                    "Quotation Amount (INR)": amount,
                    "Delivery Period (Days)": days,
                    "Payment Terms": terms.strip(),
                })
            i += 1
            continue
        if i + 3 < len(lines):
            amount_match = amount_pattern.match(lines[i + 1])
            days_match = delivery_pattern.match(lines[i + 2])
            terms = lines[i + 3].strip()
            if amount_match and days_match and terms.casefold() not in ignored:
                amount = float(amount_match.group(1).replace(",", ""))
                days = int(days_match.group(1))
                if line and amount > 0 and days > 0:
                    quotations.append({
                        "Vendor Name": line,
                        "Quotation Amount (INR)": amount,
                        "Delivery Period (Days)": days,
                        "Payment Terms": terms,
                    })
                    i += 4
                    continue
        i += 1
    return quotations
