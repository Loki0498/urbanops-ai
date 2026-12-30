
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
    valid_ids = set(re.findall(r"Quotation ID:\s*(\d+)", context or ""))
    cited_ids = set(re.findall(r"\[Quotation ID:\s*(\d+)\]", answer or ""))

    if not cited_ids:
        return {
            "valid": False,
            "message": "No quotation ID citations found in the AI response."
        }

    unknown_ids = cited_ids - valid_ids
    if unknown_ids:
        return {
            "valid": False,
            "message": "Unknown quotation ID(s) cited: " + ", ".join(sorted(unknown_ids))
        }

    return {
        "valid": True,
        "message": (
            "All cited quotation IDs exist in the selected RFQ context. "
            "This checks ID existence only, not whether the AI's claims are correct."
        )
    }
