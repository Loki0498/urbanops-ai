
import streamlit as st
from google import genai

st.title("UrbanOps AI - Gemini Connection Test")

try:
    api_key = st.secrets["GEMINI_API_KEY"]

    client = genai.Client(api_key=api_key)

    with st.spinner("Connecting to Gemini..."):
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents="Introduce yourself briefly as the AI assistant for UrbanOps AI."
        )

    st.success("Gemini connection successful!")
    st.write(response.text)

except Exception as e:
    st.error("Gemini connection failed.")
    st.exception(e)
