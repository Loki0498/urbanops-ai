"""Small helpers for safely interpreting extracted document text."""


def has_readable_text(page_texts):
    """Return True only when at least one extracted PDF page has real text.

    Page separators and other UI labels must not count as extracted content.
    """
    return any(
        isinstance(page_text, str) and bool(page_text.strip())
        for page_text in (page_texts or [])
    )
