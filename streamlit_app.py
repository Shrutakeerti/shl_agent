# streamlit_app.py

import streamlit as st
import requests
import os

# -----------------------------
# CONFIG
# -----------------------------
# Falls back to localhost for local dev, but reads from an environment
# variable so the same file works against your deployed Render backend
# without editing code. Set SHL_API_URL when running this elsewhere.
DEFAULT_API_URL = os.getenv("SHL_API_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="SHL Assessment Agent",
    page_icon="🧠",
    layout="wide"
)

# -----------------------------
# SESSION STATE
# -----------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []

if "recommendations" not in st.session_state:
    st.session_state.recommendations = []

# -----------------------------
# UI HEADER
# -----------------------------
st.title("🧠 SHL Assessment Recommendation Agent")

with st.sidebar:
    api_base_url = st.text_input(
        "API base URL",
        value=DEFAULT_API_URL,
        help="Your deployed FastAPI backend, e.g. https://your-app.onrender.com",
    )

api_url = f"{api_base_url.rstrip('/')}/chat"

st.markdown(
    """
This assistant helps recruiters and hiring managers discover the right SHL assessments through conversation.

Examples:
- Hiring a Java developer with stakeholder communication responsibilities
- Add personality assessments
- Compare OPQ and Verify
- Need cognitive assessments for analysts
"""
)

st.divider()

# -----------------------------
# DISPLAY CHAT HISTORY
# -----------------------------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# -----------------------------
# USER INPUT
# -----------------------------
user_input = st.chat_input("Describe the role or ask about SHL assessments...")

if user_input:
    st.session_state.messages.append({
        "role": "user",
        "content": user_input
    })

    with st.chat_message("user"):
        st.markdown(user_input)

    try:
        payload = {"messages": st.session_state.messages}
        response = requests.post(api_url, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()

        reply = data.get("reply", "")
        recommendations = data.get("recommendations", [])
        end_of_conversation = data.get("end_of_conversation", False)

        st.session_state.messages.append({
            "role": "assistant",
            "content": reply
        })

        with st.chat_message("assistant"):
            st.markdown(reply)

            if recommendations:
                st.subheader("Recommended SHL Assessments")
                for rec in recommendations:
                    with st.container(border=True):
                        st.markdown(f"### {rec['name']}")
                        st.markdown(f"**Test Type:** {rec['test_type']}")
                        st.markdown(f"[Open Catalog Link]({rec['url']})")

            if end_of_conversation:
                st.success("Conversation completed.")

    except requests.exceptions.RequestException as e:
        st.error(f"Could not reach the API at {api_url}: {e}")
    except Exception as e:
        st.error(f"Unexpected error: {e}")