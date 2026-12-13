"""Placeholder chat page. U5 replaces it with the real interface."""

from __future__ import annotations

import uuid

import streamlit as st

from app.models.chat import MAX_MESSAGE_CHARS
from app.service import handle_message

st.set_page_config(page_title="CoursePilot")
st.title("CoursePilot")

session_id: str = st.session_state.setdefault("session_id", str(uuid.uuid4()))
history: list[tuple[str, str]] = st.session_state.setdefault("history", [])

if prompt := st.chat_input(
    "Ask about schedules or your course materials",
    max_chars=MAX_MESSAGE_CHARS,
    key="chat-message-input",
):
    with st.spinner("Thinking..."):
        reply = handle_message(session_id, prompt).reply
    history += [("user", prompt), ("assistant", reply)]

for role, message in history:
    # Plain text, not Markdown: a reply must not be able to add links or load images.
    st.chat_message(role).text(message)
