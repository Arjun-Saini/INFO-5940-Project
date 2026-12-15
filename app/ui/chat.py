"""The entry page: navigation, and the chat page with the sidebar and the current plan."""

from __future__ import annotations

import streamlit as st

from app.ui import conversation, deadlines, panel, schedules, sidebar
from app.ui.session import guarded, store


def chat_page() -> None:
    page = store()
    sidebar.show(page)
    conversation.show(page)
    panel.show(page)
    schedules.show(page)


def deadlines_page() -> None:
    page = store()
    sidebar.show_courses(page)
    deadlines.show(page)


st.set_page_config(page_title="CoursePilot", layout="wide")
current = st.navigation(
    [
        st.Page(lambda: guarded(chat_page), title="Plan and ask", url_path="chat", default=True),
        st.Page(lambda: guarded(deadlines_page), title="Deadline review", url_path="deadlines"),
    ],
    position="top",
)
current.run()
