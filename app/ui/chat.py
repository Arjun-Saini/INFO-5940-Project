"""The entry page: navigation, and the chat page with the sidebar and the current plan."""

from __future__ import annotations

import streamlit as st

from app.ui import conversation, deadlines, panel, schedules, sidebar
from app.ui.session import guarded, store


def chat_page() -> None:
    page = store()
    sidebar.show(page)
    message = conversation.ask(page)
    talk, plan = st.container(), st.container()
    # The plan is drawn first, so that it is already folded while the answer is awaited.
    with plan:
        panel.show(page)
        schedules.show(page)
    with talk:
        conversation.show(page, message)


def deadlines_page() -> None:
    page = store()
    sidebar.show_courses(page)
    deadlines.show(page)


st.set_page_config(page_title="CoursePilot", layout="wide", initial_sidebar_state=340)
current = st.navigation(
    [
        st.Page(lambda: guarded(chat_page), title="Plan and ask", url_path="chat", default=True),
        st.Page(lambda: guarded(deadlines_page), title="Deadline review", url_path="deadlines"),
    ],
    position="top",
)
current.run()
