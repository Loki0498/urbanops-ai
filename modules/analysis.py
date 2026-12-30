"""Calculations behind the recommendation, insight and progress pages."""
import pandas as pd

# Scores closer than this look identical once shown with one decimal place.
TIE_MARGIN = 0.05


def _positive(values):
    return pd.to_numeric(values, errors="coerce") > 0


def rank_quotations(quotations, price_weight, delivery_weight, rating_weight, demo_mode=False):
    """Rank the quotations of one RFQ.

    Returns a dictionary:
      excluded - quotations of vendors that are not Active; never ranked
      invalid  - missing or impossible prices or delivery periods
      blocked  - ratings that are missing, impossible or not verified
      ranked   - scored quotations, best first; empty if anything above blocks it
      leaders  - names of every vendor that shares the best score
    """
    total_weight = price_weight + delivery_weight + rating_weight
    if min(price_weight, delivery_weight, rating_weight) < 0 or total_weight <= 0:
        raise ValueError("Weights cannot be negative and at least one must be above zero.")

    active = quotations["vendor_status"] == "Active"
    eligible = quotations[active].copy()
    result = {"excluded": quotations[~active], "leaders": [], "ranked": eligible.iloc[0:0]}

    result["invalid"] = eligible[
        ~(_positive(eligible["total_amount"]) & _positive(eligible["delivery_days"]))
    ]
    rating = pd.to_numeric(eligible["vendor_rating"], errors="coerce")
    unusable = ~rating.between(0, 5)
    if not demo_mode:
        unusable |= eligible["rating_verification"] != "Verified"
    # Ratings that carry no weight cannot affect the result.
    result["blocked"] = eligible[unusable] if rating_weight else eligible.iloc[0:0]

    if eligible.empty or not result["invalid"].empty or not result["blocked"].empty:
        return result

    eligible["vendor_rating"] = rating
    eligible["price_score"] = eligible["total_amount"].min() / eligible["total_amount"] * 100
    eligible["delivery_score"] = eligible["delivery_days"].min() / eligible["delivery_days"] * 100
    eligible["rating_score"] = rating.fillna(0) / 5 * 100
    eligible["recommendation_score"] = (
        eligible["price_score"] * price_weight
        + eligible["delivery_score"] * delivery_weight
        + eligible["rating_score"] * rating_weight
    ) / total_weight

    ranked = eligible.sort_values(["recommendation_score", "vendor_name"], ascending=[False, True])
    best = ranked["recommendation_score"].iloc[0]
    result["ranked"] = ranked
    result["leaders"] = ranked.loc[
        best - ranked["recommendation_score"] < TIE_MARGIN, "vendor_name"
    ].tolist()
    return result


def summarise_rfqs(quotations):
    """Lowest, highest and difference for each RFQ.

    Quotations for different RFQs ask for different things, so their prices
    are never compared with each other.
    """
    valid = quotations[_positive(quotations["total_amount"])]
    summary = valid.groupby(["rfq_id", "rfq_description"], as_index=False).agg(
        quotations=("quotation_id", "count"),
        lowest=("total_amount", "min"),
        highest=("total_amount", "max"),
    )
    summary["difference"] = summary["highest"] - summary["lowest"]
    return summary


def summarise_vendors(quotations):
    """How often each vendor quoted, and how often it beat a competing quotation."""
    valid = quotations[_positive(quotations["total_amount"])].copy()
    groups = valid.groupby("rfq_id")["total_amount"]
    valid["lowest"] = (valid["total_amount"] == groups.transform("min")) & (groups.transform("count") > 1)
    return (
        valid.groupby("vendor_name", as_index=False)
        .agg(quotation_count=("quotation_id", "count"), times_lowest=("lowest", "sum"))
        .sort_values(["times_lowest", "vendor_name"], ascending=[False, True])
    )


def latest_site_logs(logs):
    """The newest activity record of each site, which holds its current progress."""
    return (
        logs.sort_values(["log_date", "log_id"], ascending=False)
        .drop_duplicates("site_id")
        .sort_values(["project_name", "site_name"])
    )
