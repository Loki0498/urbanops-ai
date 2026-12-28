
import streamlit as st

from modules.procurement_data import (
    get_available_rfqs,
    get_rfq_context
)

from modules.ai_assistant import (
    generate_procurement_answer,
    validate_quotation_references,
    verify_quotation_facts
)

st.title("UrbanOps AI - Live Procurement Assistant")

try:
    rfqs = get_available_rfqs()

    if not rfqs:
        st.warning("No RFQs found in the database.")

    else:
        options = {
            f"RFQ {r['rfq_id']} - {r['description']}": r["rfq_id"]
            for r in rfqs
        }

        selected = st.selectbox(
            "Select an RFQ",
            list(options.keys())
        )

        question = st.text_area(
            "Ask a procurement question",
            placeholder="Which vendor offers the lowest quotation?"
        )

        if st.button("Ask Procurement AI"):
            if not question.strip():
                st.warning("Please enter a question.")

            else:
                context = get_rfq_context(options[selected])
                api_key = st.secrets["GEMINI_API_KEY"]

                with st.spinner("Analysing live procurement data..."):
                    answer = generate_procurement_answer(
                        question,
                        context,
                        api_key
                    )

                st.subheader("AI Assistant Response")
                st.write(answer)

except Exception as error:
    st.error("Unable to load procurement information.")
    st.exception(error)

source_context = get_rfq_context(1)

# Test quotation reference validation
sample_answer = """
Metro Civil Supplies quoted INR 240,000.
[Quotation ID: 3]

ABC Construction Supplies quoted INR 250,000.
[Quotation ID: 1]
"""

validation = validate_quotation_references(
    sample_answer,
    source_context
)

print("\nQuotation Reference Validation:")
print(validation["message"])
# Test quotation fact extraction

structured_test_answer = """
Quotation ID: 1 | Amount: 250000.00 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 2 | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 3 | Amount: 245000.00 | Delivery Days: 12 | Payment Terms: 50% Advance, 50% on Delivery
"""

fact_results = verify_quotation_facts(
    structured_test_answer,
    source_context
)

print("\nQuotation Fact Verification:")
for result in fact_results:
    print(result)
    print("\n--- TEST 1: ALL QUOTATIONS INCLUDED ---")

correct_answer = """
Quotation ID: 1 | Amount: 250000.00 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 2 | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 3 | Amount: 240000.00 | Delivery Days: 12 | Payment Terms: 50% Advance, 50% on Delivery
"""

print(verify_quotation_facts(correct_answer, source_context))


print("\n--- TEST 2: ONE QUOTATION OMITTED ---")

missing_answer = """
Quotation ID: 1 | Amount: 250000.00 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 2 | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 50% Advance, 50% on Delivery
"""

print(verify_quotation_facts(missing_answer, source_context))


print("\n--- TEST 3: INCORRECT QUOTATION AMOUNT ---")

incorrect_answer = """
Quotation ID: 1 | Amount: 250000.00 | Delivery Days: 7 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 2 | Amount: 265000.00 | Delivery Days: 5 | Payment Terms: 50% Advance, 50% on Delivery
Quotation ID: 3 | Amount: 245000.00 | Delivery Days: 12 | Payment Terms: 50% Advance, 50% on Delivery
"""

print(verify_quotation_facts(incorrect_answer, source_context))

from modules.ai_assistant import verify_narrative_claims
from modules.procurement_data import get_rfq_context

context = get_rfq_context(1)

sample_answer = """
Metro Civil Supplies is the lowest-priced vendor.
Pune BuildMart offers the highest price.
Pune BuildMart offers the fastest delivery.
Metro Civil Supplies has the longest delivery period.

Metro Civil Supplies rating verification is Pending Verification.
ABC Construction Supplies rating verification is Verified.
Pune BuildMart rating verification is Pending Verification.
"""

results = verify_narrative_claims(sample_answer, context)

print("\nNARRATIVE CLAIM VERIFICATION TEST")

for result in results:
    print(result)
    from modules.ai_assistant import verify_numerical_claims

numerical_test_answer = """
Metro Civil Supplies quoted INR 240,000 and offers delivery in 12 days.
ABC Construction Supplies quoted INR 250,000 and offers delivery in 7 days.
Pune BuildMart quoted INR 265,000 and offers delivery in 5 days.

Metro Civil Supplies has a rating of 4.5.
ABC Construction Supplies has a rating of 4.5.
Pune BuildMart has a rating of 4.0.

Pune BuildMart costs INR 25,000 more than Metro Civil Supplies.
"""

numerical_results = verify_numerical_claims(
    numerical_test_answer,
    source_context
)

print("\nNUMERICAL CLAIM VERIFICATION TEST")

for result in numerical_results:
    print(result)