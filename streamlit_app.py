"""Chat page for the company assistant.  Run:  streamlit run streamlit_app.py

Talks to the FastAPI app (POST /ask). Set API_URL if it isn't on localhost:8000.
"""

import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="Company assistant")
st.title("Company assistant")
st.caption("Ask about company documents or shop data.")

# Each entry: {"role": "user" | "assistant", "content": str, "result": dict | None}
if "messages" not in st.session_state:
    st.session_state.messages = []


def show_result(result: dict) -> None:
    """Draw the extra bits under an assistant answer."""
    if result.get("route") == "docs" and result.get("sources"):
        st.caption("Sources: " + ", ".join(result["sources"]))

    if result.get("route") == "data":
        if result.get("sql"):
            with st.expander("Generated SQL"):
                st.code(result["sql"], language="sql")
        if result.get("columns"):
            st.dataframe(
                pd.DataFrame(result["rows"], columns=result["columns"]),
                hide_index=True,
            )

    if result.get("error"):
        st.error(result["error"])


@st.cache_data(ttl=300, show_spinner="Loading overview...")
def load_overview() -> dict:
    """GET /overview, cached for 5 minutes (failures are not cached)."""
    resp = requests.get(f"{API_URL}/overview", timeout=60)
    resp.raise_for_status()
    return resp.json()


# --- Sidebar: what can I ask? -------------------------------------------------
with st.sidebar:
    st.header("What can I ask?")
    try:
        overview = load_overview()
    except requests.RequestException:
        overview = None
        st.caption(f"Overview unavailable - is the API running at {API_URL}?")

    if overview:
        st.subheader("Shop database")
        for table in overview["tables"]:
            st.markdown(
                f"**{table['name']}** ({table['rows']} rows)  \n"
                + ", ".join(table["columns"])
            )
        st.subheader("Company documents")
        for doc in overview["documents"]:
            st.markdown(f"- {doc['name']}")
        st.subheader("Try asking")
        for example in overview["examples"]:
            # A click reruns the script; the question is picked up below.
            if st.button(example, key=f"example-{example}"):
                st.session_state.pending_question = example


# Replay the conversation so far (Streamlit reruns this whole script on every input).
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("result"):
            show_result(msg["result"])

typed = st.chat_input("Ask a question")
question = typed or st.session_state.pop("pending_question", None)
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                resp = requests.post(
                    f"{API_URL}/ask", json={"question": question}, timeout=120
                )
                resp.raise_for_status()
                result = resp.json()
                answer = result["answer"]
            except requests.RequestException as e:
                result = None
                answer = f"Could not reach the API at {API_URL}: {e}"
        st.markdown(answer)
        if result:
            show_result(result)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "result": result}
    )
