"""The conversation: messages, citations (US-12) and the calendar file (US-15)."""

from __future__ import annotations

import streamlit as st

from app import service
from app.models.chat import MAX_MESSAGE_CHARS, ChatResponse
from app.models.events import IcsFile
from app.models.materials import Citation
from app.ui import text
from app.ui.session import Store

UNVERIFIED = "Could not verify from your materials. Check the source before relying on this."
GOALS_CHANGED = "These schedules are from before your last change."
WELCOME = (
    "Tell me what you want from next semester, for example: I need 2 ML electives and no Friday "
    "classes. Once you keep a schedule, you can upload a syllabus and ask about it."
)
HEIGHT = 420  # with a plan below, the conversation scrolls in its own box


def ask(page: Store) -> str | None:
    """The message box. Streamlit keeps it at the bottom of the window, wherever it is called."""
    message = st.chat_input(
        "Ask about schedules or your course materials",
        max_chars=MAX_MESSAGE_CHARS,
        key="chat-message-input",
    )
    if message:
        page.focus = "chat"
    return message


def show(page: Store, message: str | None) -> None:
    planning = page.snapshot.interpretation is not None and len(page.history) > 2
    with st.container(height=HEIGHT if planning else "content", border=planning, autoscroll=True):
        if not page.history:
            st.markdown(text.plain(WELCOME))
        for number, entry in enumerate(page.history):
            if isinstance(entry, str):
                _student(entry)
            else:
                _answer(entry, number)
        for earlier in page.waiting:
            _student(earlier)
            with st.chat_message("assistant"):
                st.caption("Still working on this...")
        if page.waiting and not message:
            _watch(page, len(page.history))
        if message:
            _student(message)
            with st.chat_message("assistant"), st.spinner("Thinking..."):
                _send(page, message)
            st.rerun()


@st.fragment(run_every=2)
def _watch(page: Store, seen: int) -> None:
    """Show the answer of a run the student left, once it is there."""
    if not page.waiting or len(page.history) > seen:
        st.rerun()


def _send(page: Store, message: str) -> None:
    """No Streamlit calls here: one would stop this run if the student has clicked elsewhere."""
    page.waiting.append(message)
    try:
        with page.turn:
            response = service.handle_message(page.session_id, message)
            page.history += [message, response]
            page.snapshot = None
            if response.interpretation:
                # A refinement that found schedules returns them. Otherwise the old ones stay.
                page.outdated = None if response.schedules else GOALS_CHANGED
                page.focus = "plan"
            page.materials_changed()
    finally:
        page.waiting.remove(message)


def _student(message: str) -> None:
    with st.chat_message("user"):
        st.markdown(text.reply(message))


def _answer(answer: ChatResponse, number: int) -> None:
    with st.chat_message("assistant"):
        if answer.error:
            st.error(text.plain(answer.reply))
            return
        st.markdown(text.reply(answer.reply))
        if answer.verified is False:
            st.warning(UNVERIFIED, icon=":material/warning:")
        if answer.citations:
            with st.container(horizontal=True):
                for citation in answer.citations:
                    _citation(citation, f"chat-{number}-citation-{citation.label}")
        if answer.calendar_file:
            download(answer.calendar_file, f"chat-{number}-calendar")


def _citation(citation: Citation, key: str) -> None:
    with st.popover(text.plain(f"[{citation.label}]"), key=key):
        source(citation)


def source(citation: Citation) -> None:
    """Where a passage is, and its text."""
    section = f", {text.plain(citation.section)}" if citation.section else ""
    page = "pp." if "-" in citation.pages else "p."
    st.markdown(
        f"**{text.plain(citation.document)}**{section}, {page} {text.plain(citation.pages)}"
    )
    st.markdown(text.reply(citation.text))


def download(file: IcsFile, key: str) -> None:
    plural = "" if file.event_count == 1 else "s"
    st.download_button(
        f"Download {file.event_count} confirmed deadline{plural} (.ics)",
        file.content,
        file_name=file.filename,
        mime="text/calendar",
        key=key,
        on_click="ignore",
        icon=":material/calendar_month:",
    )
