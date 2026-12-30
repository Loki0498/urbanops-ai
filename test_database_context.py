
from modules.procurement_data import (
    get_available_rfqs,
    get_rfq_context
)


def test_get_available_rfqs_returns_records():
    rfqs = get_available_rfqs()

    assert isinstance(rfqs, list)

    if rfqs:
        assert "rfq_id" in rfqs[0]
        assert "description" in rfqs[0]
        assert "project_name" in rfqs[0]


def test_get_rfq_context_returns_vendor_information():
    rfqs = get_available_rfqs()

    if not rfqs:
        return

    context = get_rfq_context(rfqs[0]["rfq_id"])

    assert isinstance(context, str)
    assert "Vendor Quotations" in context
