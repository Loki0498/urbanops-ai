"""The Document Intelligence page with real uploaded files."""
from pathlib import Path

import pytest

from tests.test_document_regressions import SAMPLE, make_pdf
from utils.database import get_connection
from utils.sample_data import load_sample_data


@pytest.fixture
def upload(open_page):
    def _upload(data):
        app = open_page("Document Intelligence")
        app.file_uploader[0].upload("file.pdf", data, "application/pdf")
        return app.run()
    return _upload


def test_sample_upload_and_import(upload):
    load_sample_data()
    with get_connection() as connection:
        connection.execute("DELETE FROM quotations")
    app = upload(Path(SAMPLE).read_bytes())
    assert not app.exception and not app.error
    next(b for b in app.button if b.label.startswith("Confirm")).click().run()
    assert not app.exception and not app.error
    with get_connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM quotations").fetchone()[0] == 3


def test_two_quotations_cannot_go_to_one_vendor(upload):
    load_sample_data()
    app = upload(Path(SAMPLE).read_bytes())
    boxes = [s for s in app.selectbox if s.label == "Match to registered vendor"]
    boxes[1].set_value(boxes[0].value)
    next(b for b in app.button if b.label.startswith("Confirm")).click().run()
    assert "same registered vendor" in app.error[0].value


def test_unread_lines_and_blank_pages_are_shown(upload):
    app = upload(make_pdf(["Vendor Quotations", "ABC USD 5,000 7 days Cash"], []))
    text = " ".join(w.value for w in app.warning)
    assert "could not be read with confidence" in text
    assert "page(s) 2" in text


def test_scanned_pdf_shows_one_warning(upload):
    app = upload(make_pdf([]))
    assert len(app.warning) == 1 and "scanned" in app.warning[0].value


def test_damaged_pdf_shows_an_error(upload):
    app = upload(b"broken")
    assert not app.exception and "damaged" in app.error[0].value
