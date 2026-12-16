"""The entry page: navigation, and the plan page with the rail, the week and the assistant."""

from __future__ import annotations

import streamlit as st

from app import service
from app.ui import (
    account,
    conversation,
    deadlines,
    panel,
    schedules,
    sidebar,
    theme,
    traces,
    week,
)  # fmt: skip
from app.ui.session import Store, guarded, store

TALK_HEIGHT = 560  # the conversation scrolls in its own box beside the plan


def _entered(active: sidebar.PageName) -> bool:
    """True once signed in or a guest. Until then the sign-in screen shows, with the rail."""
    if account.gate():
        return True
    sidebar.show_signed_out(active)
    return False


def chat_page() -> None:
    theme.apply()
    if not _entered("plan"):
        return
    page = store()
    sidebar.show(page, "plan")
    week.alert(page)
    if page.snapshot.interpretation is None and not page.snapshot.candidates:
        _start(page)
    else:
        _planning(page)


def _start(page: Store) -> None:
    """Before any plan: one centered conversation, with the message box at the bottom."""
    message = conversation.ask(page)
    with st.container(key="solo"):
        conversation.show(page, message)


def _planning(page: Store) -> None:
    """The plan on the left, the assistant on the right."""
    theme.page_header(f"{page.catalog.term} · Cornell CS", "Your week")
    plan, assistant = st.columns([1.75, 1], gap="large")
    with assistant, st.container(key="assistant"):
        st.html('<div class="cp-panel-title">Assistant</div>')
        talk = st.container(height=TALK_HEIGHT, border=False, autoscroll=True)
        message = conversation.ask(page, "Ask or refine…")
    # The plan is drawn first, so that it is already folded while the answer is awaited.
    with plan:
        _next_step(page)
        week.show(page)
        panel.show(page)
        schedules.show(page)
    with talk:
        conversation.show(page, message, welcome=False)


def _next_step(page: Store) -> None:
    """What to do after keeping a schedule, until a syllabus is uploaded."""
    if page.snapshot.active_schedule is not None and not page.documents:
        st.info(
            "Next: open **Syllabi** in the left bar and upload a syllabus PDF for one of your "
            "courses. Then ask about it here, or check its dates in **Deadlines**.",
            icon=":material/arrow_forward:",
        )


def deadlines_page() -> None:
    theme.apply()
    if not _entered("deadlines"):
        return
    page = store()
    sidebar.show(page, "deadlines")
    week.alert(page)
    deadlines.show(page)


def traces_page() -> None:
    theme.apply()
    if not service.developer_mode():  # the page isn't registered then; this is a second check
        st.switch_page(PLAN)
    if not _entered("traces"):
        return
    page = store()
    sidebar.show(page, "traces")
    traces.show(page)


st.set_page_config(
    page_title="CoursePilot", page_icon=":material/explore:", layout="wide",
    initial_sidebar_state="auto",  # collapsed below 768 px (DEC-49)
)  # fmt: skip
PLAN = st.Page(
    lambda: guarded(chat_page),
    title="Plan",
    icon=":material/calendar_month:",
    url_path="chat",
    default=True,
)
DEADLINES = st.Page(
    lambda: guarded(deadlines_page),
    title="Deadline review",
    icon=":material/event_available:",
    url_path="deadlines",
)
TRACES = st.Page(
    lambda: guarded(traces_page),
    title="Traces",
    icon=":material/monitoring:",
    url_path="traces",
)
sidebar.PAGES["plan"], sidebar.PAGES["deadlines"] = PLAN, DEADLINES
pages = [PLAN, DEADLINES]
if service.developer_mode():  # the team's trace viewer (DEC-46): students never get the page
    sidebar.PAGES["traces"] = TRACES
    pages.append(TRACES)
else:
    sidebar.PAGES.pop("traces", None)
st.navigation(pages, position="hidden").run()
