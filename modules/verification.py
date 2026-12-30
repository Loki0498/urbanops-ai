"""Deterministic checks of AI procurement claims against the selected RFQ records.

These checks cover structured values and simple, explicit statements about the
recorded quotations. They fail closed: a claim that cannot be tied to a vendor
or a recorded value is reported as not verified. They are not a substitute for
reviewing source documents or for semantic fact checking.
"""
import re

from modules.payment_terms import payment_schedule

_NOT_RECORDED = {"", "not recorded", "unknown", "none"}

_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_SCALE = r"(?:\s*(lakhs?|lacs?|crores?|cr|thousand|k)\b)?"
_MONEY = re.compile(
    rf"(?:INR|₹|\bRs\b)\s*({_NUMBER}){_SCALE}|({_NUMBER}){_SCALE}\s*(?:rupees|INR)\b|"
    rf"({_NUMBER})\s*(lakhs?|lacs?|crores?)\b",
    re.IGNORECASE,
)
_SCALES = {"l": 100_000, "c": 10_000_000, "t": 1_000, "k": 1_000}
_DURATION = re.compile(r"\b(\d+)[\s-]*(day|week)s?\b", re.IGNORECASE)
_CREDIT_AFTER = re.compile(
    r"\W*(?:credit|(?:of|from|after)\s+(?:the\s+)?(?:invoice|delivery|receipt|inspection))",
    re.IGNORECASE,
)
_RATING = re.compile(
    r"\brat(?:ing|ed)\b\s*(?:of|is|at|:)?\s*(\d+(?:\.\d+)?)|\b(\d(?:\.\d+)?)\s*/\s*5\b|"
    r"(?<![\d.])(\d(?:\.\d+)?)[- ](?:star )?rating\b",
    re.IGNORECASE,
)
_DIFFERENCE = re.compile(
    r"\bdifference|\bpremium|\bexceed(?:s|ed|ing)?\b|\bspread|\bsav(?:e|es|ed|ing|ings)\b|\b(?:more|less|higher|lower|"
    r"cheaper|costlier|faster|slower|longer|shorter|earlier|later|quicker)\b",
    re.IGNORECASE,
)
_NEGATION_BEFORE = re.compile(
    r"(?:\bnot\b(?!\s+only)|n['’]t\b|\bnever\b|\bno longer\b|\bneither\b|\bnor\b)[^,;:]{0,30}$",
    re.IGNORECASE,
)
_ORDINAL = r"(?<!second[- ])(?<!third[- ])(?<!next[- ])"
_NOT_PRICE = r"(?!\W+(?:\w+\W+)?(?:rat(?:ing|ed)|risk|deliver|lead|score))"
_RANKINGS = [
    ("Lowest-priced vendor", "amount", min,
     rf"{_ORDINAL}\blowest\b{_NOT_PRICE}|\bcheapest\b|\bleast expensive\b|\bbest price\b|"
     r"\bmost (?:affordable|economical)\b"),
    ("Highest-priced vendor", "amount", max,
     rf"{_ORDINAL}\bhighest\b{_NOT_PRICE}|\bmost expensive\b|\bcostliest\b"),
    ("Fastest delivery", "delivery", min, rf"{_ORDINAL}\b(?:fastest|quickest|shortest|soonest)\b"),
    ("Slowest delivery", "delivery", max, rf"{_ORDINAL}\b(?:slowest|longest)\b"),
    ("Highest-rated vendor", "rating", max,
     rf"{_ORDINAL}\b(?:highest|best|top)[- ]rated\b|{_ORDINAL}\bhighest (?:\w+ )?rating\b"),
]
_OTHER_VENDORS_FOLLOW = re.compile(
    r"\b(?:than|compared|versus|vs|against|over|above|below|followed by|ahead of|exceed(?:s|ing))\b",
    re.IGNORECASE,
)
_OTHER_SUBJECT = re.compile(
    r"\W*(?:the\s+)?(?:others?|remaining|both|all|neither|each|every|management)\b", re.IGNORECASE
)
_COMPARISONS = [
    # (claim, field, +1 when the subject should be higher or -1 when lower, wording)
    ("Cheaper than", "amount", -1,
     r"\bcheaper\b|\bless (?:expensive|costly)\b|\bmore (?:affordable|economical)\b|"
     r"\blower[- ](?:priced|cost|price|quotation|quote|bid|amount)\b"),
    ("More expensive than", "amount", 1,
     r"\bmore (?:expensive|costly)\b|\bcostlier\b|\bpricier\b|\bless affordable\b|"
     r"\bhigher[- ](?:priced|cost|price|quotation|quote|bid|amount)\b"),
    ("Faster than", "delivery", -1, r"\b(?:faster|quicker|sooner|earlier|shorter)\b"),
    ("Slower than", "delivery", 1, r"\b(?:slower|later|longer)\b"),
    ("Better rated than", "rating", 1, r"\b(?:higher|better)[- ]rat(?:ed|ing)\b"),
    ("Lower rated than", "rating", -1, r"\b(?:lower|worse)[- ]rat(?:ed|ing)\b"),
]
_ADVANCE = re.compile(
    r"\b(?:(\d{1,3})\s*(?:%|per\s?cent)|(full))\s+(?:payment\s+)?(?:in\s+|as\s+)?(?:advance|upfront)\b",
    re.IGNORECASE,
)
_CREDIT = re.compile(r"\b(\d+)[\s-]*days?(?:'|’)?\s+(?:of\s+)?credit\b", re.IGNORECASE)
# Suggestions such as "negotiate a 50% advance" are not claims about the records.
_SUGGESTION = re.compile(
    r"\b(?:negotiat\w*|request\w*|ask|should|could|consider\w*|reduc\w*|instead|try|seek|"
    r"propos\w*|prefer\w*|convert\w*|if|avoid\w*|recommend\w*|suggest\w*)\b", re.IGNORECASE,
)
_NUMBER_WORDS = {
    word: str(number) for number, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split(), start=1)
}
_SPELLED_PERIOD = re.compile(
    r"\b(" + "|".join(_NUMBER_WORDS) + r")(?=[\s-]+(?:day|week)s?\b)", re.IGNORECASE
)
_AFTER_SHORT_NAME = (
    r"(?=['’]s\b|\s*:|\s+(?:is|was|has|had|quoted?|quotes|offers?|offered|costs?|charges?|delivers?|"
    r"can|will|provides?|requires?|submitted|needs?|asks?|bid|remains)\b)"
)


def _field(block, label):
    match = re.search(rf"^{label}:[ \t]*(.*?)[ \t]*$", block, re.MULTILINE | re.IGNORECASE)
    return match.group(1) if match else None


def _records(context):
    """Read the quotation blocks written by get_rfq_context."""
    records = []
    for block in re.split(r"(?=^Vendor \d+:)", context or "", flags=re.MULTILINE):
        name = re.search(r"^Vendor \d+:[ \t]*(.+?)[ \t]*$", block, re.MULTILINE)
        qid = re.search(r"^Quotation ID:[ \t]*(\d+)[ \t]*$", block, re.MULTILINE)
        amount = re.search(rf"INR\s*({_NUMBER})", _field(block, "Quotation Amount") or "")
        if not (name and qid and amount):
            continue
        days = re.match(r"(\d+)\s*days", _field(block, "Delivery Period") or "", re.IGNORECASE)
        rating = re.match(r"\d+(?:\.\d+)?", _field(block, "Vendor Rating") or "")
        records.append({
            "vendor": name.group(1),
            "quotation_id": qid.group(1),
            "amount": float(amount.group(1).replace(",", "")),
            "delivery": int(days.group(1)) if days else None,
            "rating": float(rating.group(0)) if rating else None,
            "verification": _field(block, "Rating Verification"),
            "payment": _field(block, "Payment Terms"),
        })
    return records


def _mentions(text, records):
    """Return (position, record) for each vendor named, longest names first."""
    found, masked = [], text
    for record in sorted(records, key=lambda r: len(r["vendor"]), reverse=True):
        pattern = r"(?<!\w)" + re.escape(record["vendor"]) + r"(?!\w)"
        for match in re.finditer(pattern, masked, re.IGNORECASE):
            found.append((match.start(), record))
        masked = re.sub(pattern, lambda m: "\0" * len(m.group(0)), masked, flags=re.IGNORECASE)

    # Answers often shorten "Metro Civil Supplies" to "Metro". Accept the first
    # word only when it belongs to one vendor and is used like a name.
    first_words = [record["vendor"].split()[0] for record in records]
    for record, word in zip(records, first_words, strict=True):
        if len(word) >= 3 and first_words.count(word) == 1:
            short = rf"(?<!\w){re.escape(word)}{_AFTER_SHORT_NAME}|(?<=\bthan ){re.escape(word)}(?!\w)"
            found += [(match.start(), record) for match in re.finditer(short, masked)]
    return sorted(found, key=lambda item: item[0])


def _named(text, records):
    unique = {}
    for _, record in _mentions(text, records):
        unique.setdefault(record["quotation_id"], record)
    return list(unique.values())


def _sentences(answer):
    """Yield readable sentences, leaving out the structured validation lines."""
    text = re.sub(r"[*_`]+", "", answer or "")
    text = re.sub(r"\bRs\.\s*", "Rs ", text, flags=re.IGNORECASE)
    text = _SPELLED_PERIOD.sub(lambda m: _NUMBER_WORDS[m.group(1).lower()], text)
    for line in text.splitlines():
        line = line.strip()
        if not line or re.search(r"Quotation ID:\s*\d+\s*\|", line, re.IGNORECASE):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if sentence.strip():
                yield sentence.strip()


def _clauses(sentence, records):
    """Split a sentence so that each claim stays with its own vendor."""
    if sentence.startswith("|"):
        return [sentence]
    clauses = []
    for part in re.split(r";|,?\s+(?:while|whereas|but|although)\s+", sentence):
        start = 0
        for joint in re.finditer(r",?\s+and\s+", part, re.IGNORECASE):
            following = _mentions(part[joint.end():], records)
            before = part[start:joint.start()]
            has_verb = re.search(r"\b(?:is|are|was|has|have|offers?|quoted?|quotes|remains?)\b",
                                 before, re.IGNORECASE)
            if following and following[0][0] <= 4 and has_verb and _mentions(before, records):
                clauses.append(before)
                start = joint.end()
        clauses.append(part[start:])

    # "A is the fastest but the most expensive": the second half is still about A.
    linked, subject = [], None
    for clause in (clause.strip() for clause in clauses if clause.strip()):
        named = _named(clause, records)
        if named:
            subject = named[0]["vendor"] if len(named) == 1 else None
        elif subject and not _OTHER_SUBJECT.match(clause):
            clause = f"{subject}: {clause}"
        linked.append(clause)
    return linked


def verify_quotation_facts(answer, context):
    """Compare one structured quotation line per database quotation."""
    db = {r["quotation_id"]: r for r in _records(context)}
    if not db:
        return [{"status": "No quotation records found in database context.", "overall_match": False}]
    pattern = re.compile(
        rf"^[ \t>*\-•\d.)`]*Quotation ID:\s*(\d+)\s*\|\s*Amount:\s*(?:INR|₹)?\s*({_NUMBER})"
        r"\s*\|\s*Delivery Days:\s*(\d+|Not recorded)(?:\s*days?)?"
        r"\s*\|\s*Payment Terms:\s*(.*?)[ \t`*|]*$",
        re.MULTILINE | re.IGNORECASE,
    )
    found, results = {}, []
    duplicates = set()
    for qid, amount, days, payment in pattern.findall(re.sub(r"\*\*", "", answer or "")):
        if qid in found:
            duplicates.add(qid)
            # Keep every version: a repeated line must not hide an earlier wrong one.
        found.setdefault(qid, []).append((
            float(amount.replace(",", "")),
            int(days) if days.isdigit() else None,
            " ".join(payment.casefold().split()),
        ))
    for qid, versions in found.items():
        if qid not in db:
            results.append({"quotation_id": qid, "status": "Unknown quotation ID", "overall_match": False})
            continue
        record = db[qid]
        recorded_terms = " ".join((record["payment"] or "").casefold().split())
        amount_ok = all(abs(v[0] - record["amount"]) < 0.01 for v in versions)
        days_ok = all(v[1] == record["delivery"] for v in versions)
        payment_ok = record["payment"] is not None and all(v[2] == recorded_terms for v in versions)
        results.append({
            "quotation_id": qid, "amount_match": amount_ok,
            "delivery_match": days_ok, "payment_match": payment_ok,
            "overall_match": amount_ok and days_ok and payment_ok,
        })
    for qid in sorted(duplicates, key=int):
        results.append({"quotation_id": qid, "status": "Duplicate quotation ID in AI response", "overall_match": False})
    for qid in sorted(set(db) - set(found), key=int):
        results.append({"quotation_id": qid, "status": "Missing from AI response", "overall_match": False})
    return results


def _check(claim, expected, statement, passed):
    return {"claim": claim, "expected": expected, "statement": statement,
            "result": "Verified" if passed else "Not verified", "passed": bool(passed)}


def _ranked_vendors(clause, match, records):
    """Return the vendor that a ranking word describes, or [] if it is unclear."""
    # "A is the lowest, INR 10,000 lower than B, followed by C" ranks only A.
    rest = _OTHER_VENDORS_FOLLOW.search(clause, match.end())
    named = _named(clause[:rest.start()] if rest else clause, records)
    return named if len(named) == 1 else []


def _only_asks(clause, match, records):
    """True for "Would you prefer the lowest price?", which claims nothing."""
    if not clause.endswith("?"):
        return False
    mentions = _mentions(clause, records)
    if any(start < match.start() for start, _ in mentions):
        return False
    if not mentions:
        return True
    gap = clause[match.end():mentions[0][0]]
    return len(gap.split()) > 3 or bool(re.search(r"\bor\b", gap, re.IGNORECASE))


def _ranking_checks(clause, records):
    checks = []
    named = _named(clause, records)
    if clause.startswith("#") and not named:
        return checks
    for label, field, selector, keyword in _RANKINGS:
        match = re.search(keyword, clause, re.IGNORECASE)
        if not match or _only_asks(clause, match, records):
            continue
        values = [r[field] for r in records if r[field] is not None]
        if not values or len(values) < len(records):
            checks.append(_check(label, "Not every vendor has this value recorded", clause, False))
            continue
        winners = {r["vendor"] for r in records if r[field] == selector(values)}
        negated = _NEGATION_BEFORE.search(clause[:match.start()]) is not None
        ranked = _ranked_vendors(clause, match, records)
        passed = bool(ranked) and (ranked[0]["vendor"] in winners) != negated
        checks.append(_check(label, ", ".join(sorted(winners)), clause, passed))
    return checks


def _comparison_checks(clause, records):
    """Check statements such as "A is cheaper and faster than B"."""
    checks = []
    reversed_order = re.fullmatch(
        r"(?:compared (?:with|to)|relative to|versus) ([^,]+), (.+?)[.!]?", clause, re.IGNORECASE
    )
    if reversed_order and not re.search(r"\bthan\b", clause, re.IGNORECASE):
        clause = f"{reversed_order.group(2)} than {reversed_order.group(1)}"
    for than in re.finditer(r"\bthan\b", clause, re.IGNORECASE):
        before, after = clause[:than.start()], clause[than.end():]
        mentions = _mentions(clause, records)
        subjects = list({r["quotation_id"]: r for start, r in mentions if start < than.start()}.values())
        objects = [r for start, r in mentions if start > than.start()]
        if len(subjects) != 1:
            continue
        subject = subjects[0]
        if not objects and re.match(r"\s+(?:(?:all|any|the|both|every)\s+)*(?:others?|rest|competitors?)\b", after, re.IGNORECASE):
            objects = [r for r in records if r is not subject]
        if not objects:
            continue
        for label, field, direction, wording in _COMPARISONS:
            match = re.search(wording, before, re.IGNORECASE)
            if not match:
                continue
            compared = [subject, *objects]
            if any(r[field] is None for r in compared):
                passed = False
            else:
                true = all((subject[field] - r[field]) * direction > 0 for r in objects)
                passed = true != bool(_NEGATION_BEFORE.search(before[:match.start()]))
            expected = ", ".join(f"{r['vendor']}: {r[field]}" for r in compared)
            checks.append(_check(f"{subject['vendor']}: {label.lower()}", expected, clause, passed))
    return checks


def _recorded_advance(terms):
    """Return the recorded advance share, or None when it is not clear."""
    schedule = payment_schedule(terms)
    if schedule:
        return sum(percent for percent, words, _ in schedule if "advance" in words)
    stated = _ADVANCE.search(terms or "")
    if stated:
        return float(stated.group(1) or 100)
    return 0 if _CREDIT.search(terms or "") else None


def _payment_checks(clause, records):
    """Check stated advance percentages and credit periods."""
    mentions = _mentions(clause, records)
    if not mentions or _SUGGESTION.search(clause):
        return []
    checks = []
    for pattern, name in ((_ADVANCE, "advance payment"), (_CREDIT, "credit period")):
        for match in pattern.finditer(clause):
            owner = _owner(match.start(), mentions)
            if owner is None:
                continue
            terms = owner["payment"] or ""
            if name == "advance payment":
                true = _recorded_advance(terms) == float(match.group(1) or 100)
            else:
                true = match.group(1) in _CREDIT.findall(terms)
            passed = true != bool(_NEGATION_BEFORE.search(clause[:match.start()]))
            checks.append(_check(f"{owner['vendor']} {name}", owner["payment"], clause, passed))
    return checks


def _stated_status(clause):
    """Return what a clause says about verification: verified, pending, not, unclear or None."""
    advice = r"\b(?:should|must|needs? to|has to|have to|to|can|could|may|will)\s+(?:\w+\s+)?be\s+(?:\w+\s+)?verified"
    text = re.sub(advice, " ", clause, flags=re.IGNORECASE)
    stated = set()
    for match in re.finditer(r"\bpending\b", text, re.IGNORECASE):
        stated.add("unclear" if _NEGATION_BEFORE.search(text[:match.start()]) else "pending")
    if re.search(r"\bunverified\b", text, re.IGNORECASE):
        stated.add("not")
    for match in re.finditer(r"\bverified\b", text, re.IGNORECASE):
        stated.add("not" if _NEGATION_BEFORE.search(text[:match.start()]) else "verified")
    if not stated:
        return None
    if stated == {"pending", "not"}:
        return "pending"
    return stated.pop() if len(stated) == 1 else "unclear"


def _status_checks(clause, records):
    stated = _stated_status(clause)
    if stated is None:
        return []
    if clause.endswith("?") and not re.search(r"\b(?:is|are|being|been)\s+(?:\w+\s+)?(?:un)?verified\b", clause, re.IGNORECASE):
        return []  # "Should we request verified documents?" claims nothing.
    checks = []
    for record in _named(clause, records):
        recorded = (record["verification"] or "").casefold()
        if recorded in _NOT_RECORDED:
            accepted = {"not"}
        else:
            accepted = {"verified": {"verified"}, "pending verification": {"pending", "not"},
                        "not verified": {"not"}}.get(recorded, set())
        checks.append(_check(f"{record['vendor']} rating verification",
                             record["verification"] or "Not recorded", clause, stated in accepted))
    return checks


def _citation_checks(sentence, records):
    cited = cited_quotation_ids(sentence)
    named = _named(sentence, records)
    if not cited or not named:
        return []
    expected = {r["quotation_id"] for r in named}
    return [_check("Citation belongs to the vendor named",
                   ", ".join(f"{r['vendor']} = Quotation {r['quotation_id']}" for r in named),
                   sentence, cited <= expected)]


def cited_quotation_ids(text):
    """Return every ID cited as [Quotation ID: 1] or [Quotation IDs: 1, 2]."""
    groups = re.findall(r"\[Quotation IDs?:\s*([^\]]+)\]", text or "", re.IGNORECASE)
    return {number for group in groups for number in re.findall(r"\d+", group)}


def verify_narrative_claims(answer, context):
    """Check rankings, comparisons, payment terms, rating status and citations."""
    records = _records(context)
    if not records:
        return [{"claim": "Database records", "expected": "Vendor quotation records", "result": "Could not verify", "passed": False}]
    rankings, comparisons, payments, statuses, citations = [], [], [], [], []
    for sentence in _sentences(answer):
        for clause in _clauses(sentence, records):
            rankings += _ranking_checks(clause, records)
            comparisons += _comparison_checks(clause, records)
            payments += _payment_checks(clause, records)
            statuses += _status_checks(clause, records)
        citations += _citation_checks(sentence, records)
    return rankings + comparisons + payments + statuses + citations or [{"claim": "Narrative claims", "expected": "A supported ranking or rating-status statement", "result": "No supported claim detected; nothing was verified", "passed": False}]


def _money(match):
    number, scale = next(match.group(i, i + 1) for i in (1, 3, 5) if match.group(i))
    factor = _SCALES[scale[0].lower()] if scale else 1
    return float(number.replace(",", "")) * factor


def _owner(position, mentions):
    """The vendor a value belongs to: the only one named, or the last one before it."""
    names = {r["quotation_id"] for _, r in mentions}
    if len(names) == 1:
        return mentions[0][1]
    before = [r for start, r in mentions if start < position]
    return before[-1] if before else None


def _numeric(claim, expected, stated, passed):
    return {"claim": claim, "expected": expected, "AI stated": stated,
            "result": "Verified" if passed else "Mismatch", "passed": bool(passed)}


def _value_check(field, label, stated, position, clause, records, mentions):
    """Compare one stated price or delivery time with the recorded values."""
    owner = _owner(position, mentions)
    known = [r for r in records if r[field] is not None]
    if owner is not None and owner[field] is not None and abs(stated - owner[field]) < 0.01:
        return _numeric(f"{owner['vendor']} {label}", owner[field], stated, True)
    if _DIFFERENCE.search(clause):
        named = [r for _, r in mentions if r[field] is not None]
        first = named or known
        second = named if len({r["quotation_id"] for r in named}) > 1 else known
        gaps = {round(abs(a[field] - b[field]), 2) for a in first for b in second
                if a["quotation_id"] != b["quotation_id"]}
        return _numeric(f"Difference in {label}", ", ".join(f"{g:,.0f}" for g in sorted(gaps)),
                        stated, any(abs(stated - gap) < 0.01 for gap in gaps))
    if owner is not None:
        return _numeric(f"{owner['vendor']} {label}", owner[field], stated, False)
    values = sorted({r[field] for r in known})
    return _numeric(f"{label.capitalize()} not linked to a vendor",
                    ", ".join(f"{v:,.0f}" for v in values), stated, stated in values)


def verify_numerical_claims(answer, context):
    """Check stated prices, price differences, delivery times and ratings."""
    records = _records(context)
    if not records:
        return [{"claim": "Numerical claims", "expected": "Database quotation records", "result": "Could not verify", "passed": False}]
    results = []
    for sentence in _sentences(answer):
        for clause in _clauses(sentence, records):
            mentions = _mentions(clause, records)
            for match in _MONEY.finditer(clause):
                results.append(_value_check("amount", "quotation amount", _money(match),
                                            match.start(), clause, records, mentions))
            if clause.startswith("|") and len(_named(clause, records)) == 1:
                # Table cells often leave out the currency sign.
                for cell in clause.strip("| ").split("|"):
                    if re.fullmatch(_NUMBER, cell.strip()) and float(cell.replace(",", "")) >= 1000:
                        results.append(_value_check("amount", "quotation amount", float(cell.replace(",", "")),
                                                    len(clause), clause, records, mentions))
            if not mentions:
                continue
            for match in _DURATION.finditer(clause):
                if _CREDIT_AFTER.match(clause[match.end():]):
                    continue
                days = int(match.group(1)) * (7 if match.group(2).lower() == "week" else 1)
                results.append(_value_check("delivery", "delivery period", days,
                                            match.start(), clause, records, mentions))
            for match in _RATING.finditer(clause):
                owner = _owner(match.start(), mentions)
                if owner is None:
                    continue
                stated = float(match.group(1) or match.group(2) or match.group(3))
                results.append(_numeric(f"{owner['vendor']} rating", owner["rating"], stated,
                                        owner["rating"] is not None and abs(stated - owner["rating"]) < 0.01))
    return results or [{"claim": "Numerical claims", "expected": "No numerical claims detected", "result": "Not checked", "passed": False}]


def run_all_checks(answer, context):
    """Run every check once, so that the screen and the PDF report always agree."""
    valid_ids = {r["quotation_id"] for r in _records(context)}
    cited = cited_quotation_ids(answer)
    unknown = cited - valid_ids
    facts = verify_quotation_facts(answer, context)
    narrative = verify_narrative_claims(answer, context)
    numerical = verify_numerical_claims(answer, context)
    summary = {
        "Quotation IDs cited exist": bool(cited) and not unknown,
        "Structured quotation data matches": all(r["overall_match"] for r in facts),
        "Rankings, comparisons, payment terms, rating status and citations": all(r["passed"] for r in narrative),
        "Prices, delivery times and ratings": all(r["passed"] for r in numerical),
    }
    return {"summary": summary, "passed": all(summary.values()),
            "facts": facts, "narrative": narrative, "numerical": numerical}


def failed_claims(checks):
    """Describe each failed check in one line, so users see what is wrong."""
    lines = []
    for row in checks["facts"]:
        if not row["overall_match"]:
            wrong = [name for name in ("amount", "delivery", "payment") if row.get(f"{name}_match") is False]
            reason = row.get("status") or f"{', '.join(wrong)} differs from the records"
            lines.append(f"Quotation {row.get('quotation_id', 'data')}: {reason}")
    for row in checks["narrative"]:
        if not row["passed"]:
            lines.append(f"{row.get('statement', row['claim'])} (Records: {row['expected']})")
    for row in checks["numerical"]:
        if not row["passed"]:
            stated = f" stated as {row['AI stated']:,g}" if "AI stated" in row else ""
            lines.append(f"{row['claim']}{stated} (Records: {row['expected']})")
    return list(dict.fromkeys(lines))
