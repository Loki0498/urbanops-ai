
import streamlit as st
from google import genai

from modules.ai_assistant import MODEL_NAME

st.title("UrbanOps AI - Gemini Connection Test")

try:
    api_key = st.secrets["GEMINI_API_KEY"]

    client = genai.Client(api_key=api_key)

    with st.spinner("Connecting to Gemini..."):
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents="Introduce yourself briefly as the AI assistant for UrbanOps AI."
        )

    st.success("Gemini connection successful!")
    st.write(response.text)

except Exception as e:
    st.error("Gemini connection failed.")
    st.write(type(e).__name__)
