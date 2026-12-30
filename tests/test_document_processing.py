from modules.document_processing import has_readable_text


def test_empty_or_scanned_pdf_pages_are_not_readable():
    assert has_readable_text(["", "   ", "\n\t"]) is False


def test_page_separator_alone_is_not_readable():
    # The UI's page labels are added separately and must not count as content.
    assert has_readable_text(["", ""]) is False


def test_any_page_with_text_is_readable():
    assert has_readable_text(["", "  quotation text  ", ""]) is True


def test_missing_page_text_list_is_not_readable():
    assert has_readable_text(None) is False
