
import streamlit as st

from modules.procurement_data import (
    get_available_rfqs,
    get_rfq_context
)

st.title("UrbanOps AI - Database Connection Test")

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
            "Select a Request for Quotation",
            list(options.keys())
        )

        if st.button("Retrieve Procurement Data"):
            context = get_rfq_context(options[selected])

            st.success("Database retrieval successful!")
            st.subheader("Retrieved Procurement Information")
            st.text(context)

except Exception as error:
    st.error("Database retrieval failed.")
    st.exception(error)
