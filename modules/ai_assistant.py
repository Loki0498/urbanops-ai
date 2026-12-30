
from google import genai
import re
import pandas as pd


MODEL_NAME = "gemini-3.5-flash-lite"


def generate_procurement_answer(question, context, api_key):
    """
    Generate a source-aware AI answer using procurement
    information supplied by the UrbanOps AI application.
    """

    if not question or not question.strip():
        raise ValueError("Please enter a procurement question.")

    if not context or not context.strip():
        raise ValueError("No procurement information is available.")

    if not api_key:
        raise RuntimeError("Gemini API key is missing. Check your Streamlit secrets.")

    try:
        client = genai.Client(api_key=api_key)

        prompt = f"""
You are the Procurement AI Assistant for UrbanOps AI.

Your role is to help managers understand procurement,
vendor quotations, delivery timelines and procurement risks.

IMPORTANT RULES:

1. Use only the procurement information supplied below
   for factual claims.

2. Never invent vendor names, prices, delivery periods,
   payment terms, ratings or verification statuses.

3. Clearly distinguish recorded facts, analysis and
   risks requiring further investigation.

4. Every important factual statement must include
   an appropriate source reference.

5. Whenever you mention a quotation amount, delivery
   period or payment term, cite its exact quotation ID.

6. Use quotation references in this exact format:
   [Quotation ID: 1]
   [Quotation ID: 2]
   [Quotation ID: 3]

7. You may also cite the RFQ or vendor:
   [Source: RFQ ID 1]
   [Source: Metro Civil Supplies]

8. Never invent quotation IDs or source references.

9. If information is missing, explicitly state:
   "This information is not available in the supplied records."

10. Never claim a vendor rating is verified unless
    its verification status is recorded as Verified.

11. Explain potential risks as analysis, not as
    confirmed events.

12. Do not make final purchasing decisions.

RESPONSE FORMAT:

## 1. Executive Summary
Give a brief overview of the findings.

## 2. Recorded Facts
List relevant facts with source references.

## 3. Comparative Analysis
Compare vendor prices, delivery periods and other
available procurement information.

4. Every important factual statement must include a
   source reference using the exact RFQ ID, vendor name,
   or quotation ID found in the supplied information.

5. Whenever you mention a vendor's quotation amount,
   delivery period, or payment terms, you MUST cite
   its exact quotation ID.

6. Use quotation references in this exact format:
   [Quotation ID: 1]
   [Quotation ID: 2]
   [Quotation ID: 3]

7. You may also include vendor references, for example:
   [Source: Metro Civil Supplies]

8. Never invent quotation IDs, source references
   or database records.
PROCUREMENT INFORMATION:

{context}

USER QUESTION:

{question}

Generate a clear, professional and evidence-based response.

At the end of your response, include a section titled:

## 7. QUOTATION DATA FOR VALIDATION

For every vendor quotation discussed, provide one line
using this exact format:

Quotation ID: 1 | Amount: 250000 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery

Rules:
- Use the exact quotation ID from the supplied records.
- Use numeric amounts without currency symbols or commas.
- Use delivery periods as whole numbers of days.
- Copy payment terms exactly from the database.
- Never guess or calculate missing values.
- Include every quotation used in your analysis.

- IMPORTANT FORMATTING RULE:
  Put every quotation record on a separate line.
  Leave one blank line between quotation records.
  Never combine two or more quotation records on the same line.
  Use exactly this format:

  Quotation ID: 3 | Amount: 240000.00 | Delivery Days: 12 | Payment Terms: 50% Advance, 50% on Delivery

  Quotation ID: 1 | Amount: 250000.00 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery

  Quotation ID: 2 | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 50% Advance, 50% on Delivery
"""

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        if response.text:
            return response.text

        raise RuntimeError("The AI model returned an empty response.")

    except Exception as error:
        raise RuntimeError(f"Unable to generate an AI response: {error}") from error
def validate_quotation_references(answer, context):
    """Check whether quotation IDs cited by AI exist in the supplied context."""

    valid_ids = set(
        re.findall(r"Quotation ID:\s*(\d+)", context)
    )

    cited_ids = set(
        re.findall(r"\[Quotation ID:\s*(\d+)\]", answer)
    )

    if not cited_ids:
        return {
            "valid": False,
            "message": "No quotation ID citations found in the AI response."
        }

    unknown_ids = cited_ids - valid_ids

    if unknown_ids:
        return {
            "valid": False,
            "message": (
                "Unknown quotation ID(s) cited: "
                + ", ".join(sorted(unknown_ids))
            )
        }

    return {
        "valid": True,
        "message": (
            "All cited quotation IDs exist in the selected RFQ context. "
            "This checks ID existence only, not whether the AI's claims are correct."
        )
    }

def verify_quotation_facts(answer, context):
    """
    Compare quotation amounts, delivery periods and payment
    terms against database records.

    Also detect missing and duplicate quotation records.
    """

    database_records = {}

    # Extract quotation records from database context
    blocks = re.split(r"(?=Vendor \d+:)", context)

    for block in blocks:
        id_match = re.search(r"Quotation ID:\s*(\d+)", block)

        if not id_match:
            continue

        qid = id_match.group(1)

        amount_match = re.search(
            r"Quotation Amount:\s*INR\s*([\d,]+(?:\.\d+)?)",
            block
        )

        delivery_match = re.search(
            r"Delivery Period:\s*(\d+)\s*days",
            block
        )

        payment_match = re.search(
            r"Payment Terms:\s*([^\r\n]+)",
            block
        )

        database_records[qid] = {
            "amount": (
                float(amount_match.group(1).replace(",", ""))
                if amount_match else None
            ),
            "delivery_days": (
                int(delivery_match.group(1))
                if delivery_match else None
            ),
            "payment_terms": (
                payment_match.group(1).strip()
                if payment_match else None
            )
        }

    # Extract structured quotation data from AI response
    pattern = (
        r"Quotation ID:\s*(\d+)\s*\|\s*"
        r"Amount:\s*([\d,.]+)\s*\|\s*"
        r"Delivery Days:\s*(\d+)\s*\|\s*"
        r"Payment Terms:\s*(.*?)"
        r"(?=\s*Quotation ID:|\s*$)"
    )

    ai_records = re.findall(pattern, answer, re.DOTALL)

    if not database_records:
        return [{
            "status": "No quotation records found in database context.",
            "overall_match": False
        }]

    if not ai_records:
        return [{
            "status": "No structured quotation data found in AI response.",
            "overall_match": False
        }]

    results = []
    checked_ids = set()
    duplicate_ids = set()

    for qid, amount, days, payment in ai_records:

        # Detect duplicate quotation IDs in AI output
        if qid in checked_ids:
            duplicate_ids.add(qid)
            continue

        checked_ids.add(qid)

        # Detect quotation IDs that do not exist in the database
        if qid not in database_records:
            results.append({
                "quotation_id": qid,
                "status": "Unknown quotation ID",
                "overall_match": False
            })
            continue

        db = database_records[qid]

        amount_match = (
            db["amount"] is not None
            and abs(
                float(amount.replace(",", "")) - db["amount"]
            ) < 0.01
        )

        delivery_match = (
            db["delivery_days"] is not None
            and int(days) == db["delivery_days"]
        )

        payment_match = (
            db["payment_terms"] is not None
            and " ".join(payment.lower().split())
            == " ".join(db["payment_terms"].lower().split())
        )

        results.append({
            "quotation_id": qid,
            "amount_match": amount_match,
            "delivery_match": delivery_match,
            "payment_match": payment_match,
            "overall_match": (
                amount_match and delivery_match and payment_match
            )
        })

    # Flag duplicate quotation IDs
    for qid in duplicate_ids:
        results.append({
            "quotation_id": qid,
            "status": "Duplicate quotation ID in AI response",
            "overall_match": False
        })

    # Detect database quotations omitted by the AI
    missing_ids = set(database_records) - checked_ids

    for qid in sorted(missing_ids, key=int):
        results.append({
            "quotation_id": qid,
            "status": "Missing from AI response",
            "overall_match": False
        })

    return results
def _parse_vendor_records(context):
    """Parse the structured vendor blocks produced by get_rfq_context."""
    records = []
    blocks = re.split(r"(?=Vendor \\d+:)", context)
    for block in blocks:
        name = re.search(r"Vendor \\d+:\\s*(.+)", block)
        amount = re.search(r"Quotation Amount:\\s*INR\\s*([\\d,]+(?:\\.\\d+)?)", block)
        delivery = re.search(r"Delivery Period:\\s*(\\d+)\\s*days", block)
        rating = re.search(r"Vendor Rating:\\s*([\\d.]+)", block)
        status = re.search(r"Rating Verification:\\s*([^\\r\\n]+)", block)
        if not (name and amount and delivery):
            continue
        records.append({
            "vendor": name.group(1).strip(),
            "amount": float(amount.group(1).replace(",", "")),
            "delivery_days": int(delivery.group(1)),
            "rating": float(rating.group(1)) if rating else None,
            "verification": status.group(1).strip() if status else None,
        })
    return records


def verify_narrative_claims(answer, context):
    """Verify vendor-ranking and rating-status claims within the same sentence.

    This is a deterministic heuristic, not a full natural-language entailment
    system. It deliberately fails closed when a claim cannot be tied to one
    vendor in the same sentence.
    """
    records = _parse_vendor_records(context)
    if not records:
        return [{
            "claim": "Database records",
            "expected": "Vendor quotation records",
            "result": "Could not verify",
            "passed": False,
        }]

    sentences = [
        part.strip() for part in re.split(r"(?<=[.!?])\\s+|\\n+", answer)
        if part.strip()
    ]
    checks = []

    rankings = [
        ("Lowest-priced vendor", min(records, key=lambda x: x["amount"]),
         r"lowest[- ]priced|lowest price|lowest cost|cheapest"),
        ("Highest-priced vendor", max(records, key=lambda x: x["amount"]),
         r"highest[- ]priced|highest price|most expensive"),
        ("Fastest delivery", min(records, key=lambda x: x["delivery_days"]),
         r"fastest delivery|fastest"),
        ("Slowest delivery", max(records, key=lambda x: x["delivery_days"]),
         r"longest delivery|slowest delivery|longest"),
    ]

    for label, expected_record, keyword_pattern in rankings:
        claim_sentences = [
            sentence for sentence in sentences
            if re.search(keyword_pattern, sentence, re.IGNORECASE)
        ]
        if not claim_sentences:
            continue

        for sentence in claim_sentences:
            mentioned = [
                record for record in records
                if re.search(r"(?<![\\w])" + re.escape(record["vendor"]) + r"(?![\\w])",
                             sentence, re.IGNORECASE)
            ]
            passed = (
                len(mentioned) == 1
                and mentioned[0]["vendor"].casefold()
                == expected_record["vendor"].casefold()
            )
            checks.append({
                "claim": label,
                "expected": expected_record["vendor"],
                "statement": sentence,
                "result": "Verified" if passed else "Not verified",
                "passed": passed,
            })

    # Status claims must pair the vendor and exact status in one sentence.
    for record in records:
        status = record["verification"]
        if not status:
            continue
        status_sentences = [
            sentence for sentence in sentences
            if re.search(r"rating|verified|verification|pending",
                         sentence, re.IGNORECASE)
            and re.search(r"(?<![\\w])" + re.escape(record["vendor"]) + r"(?![\\w])",
                          sentence, re.IGNORECASE)
        ]
        for sentence in status_sentences:
            passed = status.casefold() in sentence.casefold()
            checks.append({
                "claim": f"{record['vendor']} rating verification",
                "expected": status,
                "statement": sentence,
                "result": "Verified" if passed else "Not verified",
                "passed": passed,
            })

    if not checks:
        return [{
            "claim": "Narrative claims",
            "expected": "A supported ranking or rating-status statement",
            "result": "No supported claim detected; nothing was verified",
            "passed": False,
        }]
    return checks


def verify_numerical_claims(answer, context):
    """
    Check numerical claims about vendor prices,
    delivery periods, ratings and price differences.
    """

    records = []
    blocks = re.split(r"(?=Vendor \d+:)", context)

    for block in blocks:
        name = re.search(r"Vendor \d+:\s*(.+)", block)
        amount = re.search(
            r"Quotation Amount:\s*INR\s*([\d,]+(?:\.\d+)?)",
            block
        )
        delivery = re.search(
            r"Delivery Period:\s*(\d+)\s*days",
            block
        )
        rating = re.search(
            r"Vendor Rating:\s*([\d.]+)",
            block
        )

        if not name or not amount or not delivery:
            continue

        records.append({
            "vendor": name.group(1).strip(),
            "amount": float(amount.group(1).replace(",", "")),
            "delivery": int(delivery.group(1)),
            "rating": float(rating.group(1)) if rating else None
        })

    if not records:
        return [{
            "claim": "Numerical claims",
            "expected": "Database quotation records",
            "result": "Could not verify",
            "passed": False
        }]

    results = []

    def add_result(claim, expected, actual, passed):
        results.append({
            "claim": claim,
            "expected": expected,
            "AI stated": actual,
            "result": "Verified" if passed else "Mismatch",
            "passed": bool(passed)
        })
    # Check individual vendor prices, delivery and ratings
    sentences = re.split(r"(?<=[.!?])\s+|\n+", answer)

    for vendor in records:
        for sentence in sentences:
            matched_vendors = [
                record for record in records
                if record["vendor"].lower() in sentence.lower()
            ]

            if len(matched_vendors) != 1:
                continue

            if matched_vendors[0]["vendor"] != vendor["vendor"]:
                continue

            # Check currency amounts associated with this vendor
                        # Check currency amounts associated with this vendor
            if (
                re.search(r"INR|₹|Rs\.?", sentence, re.I)
                and not re.search(
                    r"difference|premium|more than|less than",
                    sentence,
                    re.I
                )
            ):
                amounts = re.findall(
                    r"(?:INR|₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)",
                    sentence,
                    re.I
                )

                for value in amounts:
                    stated = float(value.replace(",", ""))
                    add_result(
                        f"{vendor['vendor']} quotation amount",
                        vendor["amount"],
                        stated,
                        abs(stated - vendor["amount"]) < 0.01
                    )
            # Check delivery periods
            if re.search(r"delivery|deliver", sentence, re.I):
                days = re.findall(r"(\d+)\s*days?", sentence, re.I)

                for value in days:
                    stated = int(value)
                    add_result(
                        f"{vendor['vendor']} delivery period",
                        vendor["delivery"],
                        stated,
                        stated == vendor["delivery"]
                    )

            # Check vendor ratings
            if re.search(r"rating", sentence, re.I):
                ratings = re.findall(
                    r"rating\s*(?:of|:)?\s*([0-5](?:\.\d+)?)",
                    sentence,
                    re.I
                )

                for value in ratings:
                    stated = float(value)

                    if vendor["rating"] is not None:
                        add_result(
                            f"{vendor['vendor']} rating",
                            vendor["rating"],
                            stated,
                            abs(stated - vendor["rating"]) < 0.01
                        )

        # Check explicitly stated price differences
    expected_differences = {
        round(abs(a["amount"] - b["amount"]), 2)
        for i, a in enumerate(records)
        for b in records[i + 1:]
    }

    for sentence in sentences:
        if not re.search(
            r"difference|premium|more than|less than",
            sentence,
            re.I
        ):
            continue

        amounts = re.findall(
            r"(?:INR|₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)",
            sentence,
            re.I
        )

        if not amounts:
            continue

        # Only check amounts explicitly described as a difference.
        difference_match = re.search(
            r"(?:difference|premium|spread)\s+(?:of\s+)?(?:INR|₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)"
            r"|(?:INR|₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)\s+(?:difference|premium|spread)",
            sentence,
            re.I
        )

        if difference_match:
            value = next(
                group for group in difference_match.groups()
                if group is not None
            )
            stated = round(float(value.replace(",", "")), 2)

            add_result(
                "Price difference",
                sorted(expected_differences),
                stated,
                any(
                    abs(stated - difference) < 0.01
                    for difference in expected_differences
                )
            )

    if not results:
        return [{
            "claim": "Numerical claims",
            "expected": "No numerical claims detected",
            "result": "Not checked",
            "passed": False
        }]

    return results