
import streamlit as st

from modules.ai_assistant import generate_procurement_answer


st.title("UrbanOps AI - Procurement Assistant Test")
st.caption(
    "Developer test page. Answers here are not checked against any records. "
    "Use the Procurement AI Assistant page in app.py for checked answers."
)

context = """
RFQ: Supply of 500 bags of cement.

Vendor quotations:

1. ABC Construction Supplies
   Amount: INR 250,000
   Delivery: 7 days
   Payment: 50% advance, 50% on delivery
   Rating: 4.5 (synthetic demo rating)

2. Pune BuildMart
   Amount: INR 265,000
   Delivery: 5 days
   Payment: 30 days credit
   Rating: 4.0 (synthetic demo rating)

3. Metro Civil Supplies
   Amount: INR 240,000
   Delivery: 12 days
   Payment: 100% advance
   Rating: 4.5 (synthetic demo rating)

Required delivery: Within 14 days.

All vendor ratings above are fictional demo data.
They are not independently verified.
"""

question = st.text_input(
    "Ask a procurement question",
    value="Which vendor has the lowest quotation?"
)

if st.button("Ask Gemini"):
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
        with st.spinner("Analysing procurement information..."):
            answer = generate_procurement_answer(
                question,
                context,
                api_key
            )
    except (KeyError, FileNotFoundError):
        st.error("GEMINI_API_KEY was not found in .streamlit/secrets.toml.")
        st.stop()
    except (ValueError, RuntimeError) as error:
        st.error(str(error))
        st.stop()

    st.subheader("AI Assistant Response")
    st.write(answer)
