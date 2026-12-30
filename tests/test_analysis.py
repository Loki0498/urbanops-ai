"""Ranking, per-RFQ insights and site progress."""
import pandas as pd
import pytest

from modules.analysis import latest_site_logs, rank_quotations, summarise_rfqs, summarise_vendors
from utils import records
from utils.database import get_connection
from utils.sample_data import load_sample_data


def quotes(*rows):
    """Rows of (vendor, amount, days, rating, verification, status, rfq)."""
    defaults = (None, 100.0, 10, 4.0, "Verified", "Active", 1)
    rows = [tuple(row) + defaults[len(row):] for row in rows]
    frame = pd.DataFrame(rows, columns=[
        "vendor_name", "total_amount", "delivery_days", "vendor_rating",
        "rating_verification", "vendor_status", "rfq_id"])
    return frame.assign(quotation_id=range(1, len(frame) + 1), rfq_description="Work")


def test_scores_are_calculated_as_documented():
    result = rank_quotations(quotes(("A", 200.0, 5, 5.0), ("B", 100.0, 10, 4.0)), 50, 30, 20)
    scores = dict(zip(result["ranked"]["vendor_name"], result["ranked"]["recommendation_score"], strict=True))
    assert scores["A"] == pytest.approx(50 * 0.5 + 30 + 20)
    assert scores["B"] == pytest.approx(50 + 30 * 0.5 + 20 * 0.8)
    assert result["leaders"] == ["B"]


@pytest.mark.parametrize("status", ["Inactive", "Under Review", None, "Blacklisted"])
def test_vendor_that_is_not_active_never_wins_or_sets_the_benchmark(status):
    result = rank_quotations(
        quotes(("Cheap", 1.0, 1, 5.0, "Verified", status), ("A", 100.0), ("B", 110.0)), 50, 30, 20)
    assert result["excluded"]["vendor_name"].tolist() == ["Cheap"]
    assert result["leaders"] == ["A"]
    assert result["ranked"].iloc[0]["price_score"] == 100


def test_equal_offers_are_a_tie():
    assert rank_quotations(quotes(("B",), ("A",), ("C", 200.0)), 50, 30, 20)["leaders"] == ["A", "B"]


def test_unverified_ratings_block_unless_demo_mode_or_zero_weight():
    data = quotes(("A", 100.0, 5, 4.0, "Pending Verification"), ("B",))
    assert rank_quotations(data, 50, 30, 20)["ranked"].empty
    assert rank_quotations(data, 50, 30, 20, demo_mode=True)["leaders"] == ["A"]
    assert rank_quotations(data, 50, 30, 0)["leaders"] == ["A"]


@pytest.mark.parametrize("rating", [None, 9.0, -1.0])
def test_demo_mode_cannot_bypass_impossible_ratings(rating):
    data = quotes(("A", 100.0, 5, rating), ("B",))
    assert rank_quotations(data, 50, 30, 20, demo_mode=True)["blocked"]["vendor_name"].tolist() == ["A"]


@pytest.mark.parametrize("amount, days", [(0.0, 5), (-1.0, 5), (None, 5), (100.0, None), (100.0, 0)])
def test_invalid_quotations_block_the_ranking(amount, days):
    result = rank_quotations(quotes(("A", amount, days), ("B",)), 50, 30, 20)
    assert result["ranked"].empty and result["invalid"]["vendor_name"].tolist() == ["A"]


@pytest.mark.parametrize("weights", [(0, 0, 0), (-1, 5, 5)])
def test_impossible_weights_are_refused(weights):
    with pytest.raises(ValueError):
        rank_quotations(quotes(("A",)), *weights)


def test_prices_of_different_rfqs_are_not_mixed():
    data = quotes(("A", 100.0, 5, 4.0, "Verified", "Active", 1), ("B", 150.0, 5, 4.0, "Verified", "Active", 1),
                  ("A", 9000.0, 5, 4.0, "Verified", "Active", 2))
    assert summarise_rfqs(data)["difference"].tolist() == [50.0, 0.0]
    summary = summarise_vendors(data).set_index("vendor_name")
    assert summary.loc["A", "times_lowest"] == 1  # A lone quotation does not count as lowest.
    assert summary.loc["A", "quotation_count"] == 2


def test_latest_log_of_each_site_is_used():
    logs = pd.DataFrame({
        "log_id": [1, 2, 3, 4], "site_id": [1, 1, 1, 2], "project_name": "P", "site_name": ["X", "X", "X", "Y"],
        "log_date": ["2026-01-01", "2026-02-01", "2026-02-01", "2026-01-15"], "actual_progress": [10, 20, 30, 5]})
    assert latest_site_logs(logs)["actual_progress"].tolist() == [30, 5]


# ---------- the same rules on the real pages ----------

def metric(app, label):
    return next(m for m in app.metric if m.label == label)


@pytest.mark.parametrize("planned, actual, value, delta", [
    (50, 40, "10.0 points behind", "-10.0 points"), (40, 50, "10.0 points ahead", "10.0 points"), (50, 50, "On plan", "")])
def test_progress_gap_direction(open_page, planned, actual, value, delta):
    load_sample_data()
    records.add_site_log(1, "2026-01-01", "Start", 5, 90, 1, 9, "")
    records.add_site_log(1, "2026-02-01", "Dig", 5, planned, actual, 2, "")
    gap = metric(open_page("Progress Dashboard"), "Progress Gap")
    assert (gap.value, gap.delta) == (value, delta)
    assert metric(open_page("Progress Dashboard"), "Largest Current Delay").value == "2 days"


def test_inactive_vendor_is_named_and_not_recommended(open_page):
    load_sample_data()
    records.set_vendor_status(3, "Inactive")
    app = open_page("Procurement Recommendation")
    app.checkbox[0].check().run()
    assert "Metro Civil Supplies (Inactive)" in app.warning[0].value
    assert "Metro" not in app.success[0].value


def test_single_quotation_is_not_called_a_recommendation(open_page):
    load_sample_data()
    records.delete_quotation(2)
    records.delete_quotation(3)
    app = open_page("Procurement Recommendation")
    assert not app.success and "Only one quotation" in app.info[0].value


def test_tie_is_shown_as_a_tie(open_page):
    load_sample_data()
    with get_connection() as connection:
        connection.execute("UPDATE quotations SET total_amount = 5, delivery_days = 5")
        connection.execute("UPDATE vendors SET rating = 4, rating_verification = 'Verified'")
    app = open_page("Procurement Recommendation")
    assert not app.success and "Tie at" in app.info[0].value


def test_vendor_page_handles_unexpected_stored_statuses(open_page):
    load_sample_data()
    with get_connection() as connection:
        connection.execute("UPDATE vendors SET rating_verification = 'Checked by phone' WHERE vendor_id = 1")
        connection.execute("UPDATE vendors SET status = NULL WHERE vendor_id = 2")
    app = open_page("Vendor Records")
    box = next(s for s in app.selectbox if s.label == "Verification status for ABC Construction Supplies")
    assert box.value == "Checked by phone"


def test_vendor_status_can_be_changed(open_page):
    load_sample_data()
    app = open_page("Vendor Records")
    next(s for s in app.selectbox if s.label == "Vendor status for Pune BuildMart").set_value("Under Review")
    next(b for b in app.button if b.label == "Save status for Pune BuildMart").click().run()
    assert records.load_vendors().set_index("vendor_name").loc["Pune BuildMart", "status"] == "Under Review"


def test_quotation_removal_needs_confirmation(open_page):
    load_sample_data()
    app = open_page("Quotation Records")
    app.button[0].click().run()
    assert len(records.load_quotations()) == 3 and "confirm" in app.warning[0].value
    app.checkbox[0].check()
    app.button[0].click().run()
    assert not app.exception
    assert records.load_quotations()["quotation_id"].tolist() == [2, 1]


def test_comparison_page_handles_missing_delivery(open_page):
    load_sample_data()
    with get_connection() as connection:
        connection.execute("UPDATE quotations SET delivery_days = NULL")
    assert metric(open_page("Quotation Comparison"), "Fastest delivery").value == "Not recorded"
