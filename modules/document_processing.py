"""Helpers for safely reading uploaded PDFs and interpreting their text."""
import io
import re

from pypdf import PdfReader

MAX_PDF_MB = 25
MAX_PDF_PAGES = 500

PROJECT_FIELDS = (
    "Project Name", "Project Code", "Location", "Project Type",
    "Project Manager", "Project Status", "Planned Start Date",
    "Expected Completion Date", "RFQ Number", "Submission Deadline",
    "Actual Progress", "Planned Progress", "Reported Delay",
    "Required Delivery Period", "Payment Terms Requested",
)


def has_readable_text(page_texts):
    """Return True only when at least one extracted PDF page has real text.

    Page separators and other UI labels must not count as extracted content.
    """
    return any(
        isinstance(page_text, str) and bool(page_text.strip())
        for page_text in (page_texts or [])
    )


def read_pdf(pdf_bytes):
    """Return (page texts, numbers of pages that could not be read).

    Raises ValueError with a message that is safe to show to the user.
    """
    if len(pdf_bytes) > MAX_PDF_MB * 1024 * 1024:
        raise ValueError(f"PDF exceeds the {MAX_PDF_MB} MB upload limit.")
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
        locked = reader.is_encrypted
    except Exception as error:
        raise ValueError("The file is damaged or is not a real PDF.") from error

    if locked:
        # Many PDFs are only locked against editing and open without a password.
        try:
            opened = bool(reader.decrypt(""))
        except Exception:
            opened = False
        if not opened:
            raise ValueError("This PDF is password-protected. Upload an unlocked copy.")

    try:
        page_count = len(reader.pages)
    except Exception as error:
        raise ValueError("The pages of this PDF could not be read. It may be damaged.") from error
    if page_count == 0:
        raise ValueError("The uploaded PDF contains no pages.")
    if page_count > MAX_PDF_PAGES:
        raise ValueError(f"PDF contains {page_count} pages; the limit is {MAX_PDF_PAGES}.")

    page_texts, failed_pages = [], []
    for number in range(1, page_count + 1):
        try:
            page_texts.append(reader.pages[number - 1].extract_text() or "")
        except Exception:
            page_texts.append("")
            failed_pages.append(number)
    return page_texts, failed_pages


def extract_project_information(text):
    """Return the labelled project fields found in the text.

    A label with nothing after it is left out; it never borrows the next line.
    """
    labels = "|".join(re.escape(field) for field in PROJECT_FIELDS)
    information = {}
    for field in PROJECT_FIELDS:
        # "Delivery Location" and "Site Location" are not the project location.
        not_part_of_label = r"(?<!Delivery )(?<!Site )" if field == "Location" else ""
        match = re.search(
            rf"{not_part_of_label}\b{re.escape(field)}[^\S\n]*:[^\S\n]*(\S.*)",
            str(text or ""), re.IGNORECASE,
        )
        if match:
            value = re.split(rf"\b(?:{labels})\s*:", match.group(1), flags=re.IGNORECASE)[0].strip()
            if value:
                information[field] = value
    return information


def parse_days(text):
    """Return a delivery period in calendar days, or None if it is not clear.

    Days and weeks convert exactly. Months, ranges and working days do not, so
    they are left for a person to interpret.
    """
    value = re.sub(r"\s+", " ", str(text or "").casefold()).strip()
    if re.fullmatch(r"\d{1,4}", value):
        return int(value) or None
    if re.search(r"\bmonths?\b|\byears?\b|\bworking\b|\bbusiness\b", value):
        return None
    unit = r"(?:calendar )?(days?|d|weeks?|wks?)\b"
    if re.search(rf"\d\s*(?:-|–|—|to|or|/)\s*\d+\s*-?{unit}", value) or re.search(rf"\d\.\d+\s*{unit}", value):
        return None
    found = {
        int(number) * (7 if name.startswith("w") else 1)
        for number, name in re.findall(rf"(\d+)\s*-?{unit}", value)
    }
    return (found.pop() or None) if len(found) == 1 else None
