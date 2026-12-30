"""Deterministic checks for procurement claims against the selected RFQ context.

These checks validate structured values and simple, explicit statements. They are
not a substitute for reviewing source documents or for semantic fact checking.
"""
import re


def _records(context):
    records = []
    blocks = re.split(r"(?=^Vendor \d+:)", context or "", flags=re.MULTILINE)
    for block in blocks:
        name = re.search(r"^Vendor \d+:\s*(.+)$", block, re.MULTILINE)
        qid = re.search(r"^Quotation ID:\s*(\d+)\s*$", block, re.MULTILINE)
        amount = re.search(r"^Quotation Amount:\s*INR\s*([\d,]+(?:\.\d+)?)", block, re.MULTILINE | re.IGNORECASE)
        days = re.search(r"^Delivery Period:\s*(\d+)\s*days", block, re.MULTILINE | re.IGNORECASE)
        rating = re.search(r"^Vendor Rating:\s*([\d.]+)", block, re.MULTILINE)
        verification = re.search(r"^Rating Verification:\s*(.*?)\s*$", block, re.MULTILINE)
        payment = re.search(r"^Payment Terms:\s*(.*?)\s*$", block, re.MULTILINE)
        if not (name and qid and amount and days):
            continue
        records.append({
            "vendor": name.group(1).strip(),
            "quotation_id": qid.group(1),
            "amount": float(amount.group(1).replace(",", "")),
            "delivery": int(days.group(1)),
            "rating": float(rating.group(1)) if rating else None,
            "verification": verification.group(1).strip() if verification else None,
            "payment": payment.group(1).strip() if payment else None,
        })
    return records


def verify_quotation_facts(answer, context):
    """Compare one structured quotation line per database quotation."""
    db = {r["quotation_id"]: r for r in _records(context)}
    if not db:
        return [{"status": "No quotation records found in database context.", "overall_match": False}]
    pattern = re.compile(
        r"^Quotation ID:\s*(\d+)\s*\|\s*Amount:\s*([\d,]+(?:\.\d+)?)"
        r"\s*\|\s*Delivery Days:\s*(\d+)\s*\|\s*Payment Terms:\s*(.*?)\s*$",
        re.MULTILINE | re.IGNORECASE,
    )
    found = {}
    duplicates = set()
    for match in pattern.finditer(answer or ""):
        qid, amount, days, payment = match.groups()
        if qid in found:
            duplicates.add(qid)
        found[qid] = (float(amount.replace(",", "")), int(days), payment.strip())
    results = []
    for qid, (amount, days, payment) in found.items():
        if qid not in db:
            results.append({"quotation_id": qid, "status": "Unknown quotation ID", "overall_match": False})
            continue
        record = db[qid]
        amount_ok = abs(amount - record["amount"]) < 0.01
        days_ok = days == record["delivery"]
        payment_ok = record["payment"] is not None and " ".join(payment.casefold().split()) == " ".join(record["payment"].casefold().split())
        results.append({
            "quotation_id": qid, "amount_match": amount_ok,
            "delivery_match": days_ok, "payment_match": payment_ok,
            "overall_match": amount_ok and days_ok and payment_ok,
        })
    for qid in sorted(duplicates):
        results.append({"quotation_id": qid, "status": "Duplicate quotation ID in AI response", "overall_match": False})
    for qid in sorted(set(db) - set(found), key=int):
        results.append({"quotation_id": qid, "status": "Missing from AI response", "overall_match": False})
    return results or [{"status": "No structured quotation data found in AI response.", "overall_match": False}]


def verify_narrative_claims(answer, context):
    """Check explicit ranking and rating-status claims, accepting tied winners."""
    records = _records(context)
    if not records:
        return [{"claim": "Database records", "expected": "Vendor quotation records", "result": "Could not verify", "passed": False}]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", answer or "") if s.strip()]
    checks = []
    ranking_specs = [
        ("Lowest-priced vendor", "amount", min, r"lowest[- ]priced|lowest price|lowest cost|cheapest|most affordable"),
        ("Highest-priced vendor", "amount", max, r"highest[- ]priced|highest price|most expensive"),
        ("Fastest delivery", "delivery", min, r"fastest delivery|fastest|quickest delivery"),
        ("Slowest delivery", "delivery", max, r"longest delivery|slowest delivery|slowest"),
    ]
    for label, field, selector, keyword in ranking_specs:
        winners = selector(r[field] for r in records)
        winner_names = {r["vendor"] for r in records if r[field] == winners}
        winner_names_folded = {name.casefold() for name in winner_names}
        for sentence in sentences:
            if not re.search(keyword, sentence, re.IGNORECASE):
                continue
            mentioned = [r["vendor"] for r in records if re.search(r"(?<![\w])" + re.escape(r["vendor"]) + r"(?![\w])", sentence, re.IGNORECASE)]
            passed = len(mentioned) == 1 and mentioned[0].casefold() in winner_names_folded
            checks.append({"claim": label, "expected": ", ".join(sorted(winner_names)), "statement": sentence, "result": "Verified" if passed else "Not verified", "passed": passed})
    for record in records:
        status = record["verification"]
        if not status or status.casefold() in {"not recorded", "unknown"}:
            continue
        for sentence in sentences:
            if re.search(r"rating|verified|verification|pending", sentence, re.IGNORECASE) and re.search(r"(?<![\w])" + re.escape(record["vendor"]) + r"(?![\w])", sentence, re.IGNORECASE):
                passed = re.search(r"(?<![\w])" + re.escape(status) + r"(?![\w])", sentence, re.IGNORECASE) is not None
                checks.append({"claim": f"{record['vendor']} rating verification", "expected": status, "statement": sentence, "result": "Verified" if passed else "Not verified", "passed": passed})
    return checks or [{"claim": "Narrative claims", "expected": "A supported ranking or rating-status statement", "result": "No supported claim detected; nothing was verified", "passed": False}]


def verify_numerical_claims(answer, context):
    """Check explicit vendor-linked prices, delivery days and ratings."""
    records = _records(context)
    if not records:
        return [{"claim": "Numerical claims", "expected": "Database quotation records", "result": "Could not verify", "passed": False}]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", answer or "") if s.strip()]
    results = []
    for sentence in sentences:
        mentioned = [r for r in records if re.search(r"(?<![\w])" + re.escape(r["vendor"]) + r"(?![\w])", sentence, re.IGNORECASE)]
        if len(mentioned) != 1:
            continue
        record = mentioned[0]
        if re.search(r"INR|₹|\bRs\.?", sentence, re.IGNORECASE):
            for value in re.findall(r"(?:INR|₹|\bRs\.?)\s*([\d,]+(?:\.\d+)?)", sentence, re.IGNORECASE):
                stated = float(value.replace(",", ""))
                passed = abs(stated - record["amount"]) < 0.01
                results.append({"claim": f"{record['vendor']} quotation amount", "expected": record["amount"], "AI stated": stated, "result": "Verified" if passed else "Mismatch", "passed": passed})
        if re.search(r"delivery|deliver", sentence, re.IGNORECASE):
            for value in re.findall(r"(\d+)\s*days?", sentence, re.IGNORECASE):
                stated = int(value)
                passed = stated == record["delivery"]
                results.append({"claim": f"{record['vendor']} delivery period", "expected": record["delivery"], "AI stated": stated, "result": "Verified" if passed else "Mismatch", "passed": passed})
        if record["rating"] is not None and re.search(r"rating", sentence, re.IGNORECASE):
            for value in re.findall(r"rating\s*(?:of|:)?\s*([0-5](?:\.\d+)?)", sentence, re.IGNORECASE):
                stated = float(value)
                passed = abs(stated - record["rating"]) < 0.01
                results.append({"claim": f"{record['vendor']} rating", "expected": record["rating"], "AI stated": stated, "result": "Verified" if passed else "Mismatch", "passed": passed})
    return results or [{"claim": "Numerical claims", "expected": "No vendor-linked numerical claims detected", "result": "Not checked", "passed": False}]
