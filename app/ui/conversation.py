"""The conversation: messages, citations (US-12) and the calendar file (US-15)."""

from __future__ import annotations

import streamlit as st

from app import service
from app.models.chat import MAX_MESSAGE_CHARS, ChatResponse
from app.models.events import IcsFile
from app.models.materials import Citation
from app.ui import guide, text
from app.ui.session import Store

UNVERIFIED = "Could not verify from your materials. Check the source before relying on this."
GOALS_CHANGED = "These schedules are from before your last change."
STARTERS = (
    "I need 2 ML electives and no Friday classes",
    "When is CS 1110 offered this term?",
    "What's due this week in my courses?",
)
ASSISTANT = ":material/auto_awesome:"
PLACEHOLDER = "Ask about schedules or your course materials"


def ask(page: Store, placeholder: str = PLACEHOLDER) -> str | None:
    """The message box. At the top level Streamlit keeps it at the bottom of the window; in a
    column it stays where it is called."""
    starter: str | None = st.session_state.pop("starter-prompt", None)
    message = st.chat_input(placeholder, max_chars=MAX_MESSAGE_CHARS, key="chat-message-input")
    chosen = message or starter
    if chosen:
        page.focus = "chat"
    return chosen


def show(page: Store, message: str | None, *, welcome: bool = True) -> None:
    """The messages, then the answer to `message`, which is awaited here."""
    if welcome and not page.history and not page.waiting and not message:
        _welcome()
        guide.show(page)
    for number, entry in enumerate(page.history):
        if isinstance(entry, str):
            _student(entry)
        else:
            _answer(entry, number)
    for earlier in page.waiting:
        _student(earlier)
        with st.chat_message("assistant", avatar=ASSISTANT):
            st.caption("Still working on this...")
    if page.waiting and not message:
        _watch(page, len(page.history))
    if message:
        _student(message)
        with st.chat_message("assistant", avatar=ASSISTANT), st.spinner("Thinking..."):
            _send(page, message)
        st.rerun()


def _welcome() -> None:
    st.html(
        """
        <div class="cp-hero">
          <div class="cp-logo">CP</div>
          <h1>Plan your semester, stay on top of deadlines.</h1>
          <p>Ask for schedule options and check prerequisites. Once you keep a schedule, upload a
          syllabus to ask about it and export confirmed deadlines.</p>
        </div>
        """
    )
    with st.container(key="starters"):
        for col, prompt in zip(st.columns(len(STARTERS)), STARTERS, strict=True):
            if col.button(prompt, key=f"starter-{prompt}", width="stretch"):
                st.session_state["starter-prompt"] = prompt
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
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(text.reply(message))


def _answer(answer: ChatResponse, number: int) -> None:
    with st.chat_message("assistant", avatar=ASSISTANT):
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
    st.markdown(source_heading(citation))
    st.markdown(text.reply(citation.text))


def source_heading(citation: Citation) -> str:
    """The document, section and page, as Markdown."""
    section = f", {text.plain(citation.section)}" if citation.section else ""
    page = "pp." if "-" in citation.pages else "p."
    return f"**{text.plain(citation.document)}**{section}, {page} {text.plain(citation.pages)}"


def download(file: IcsFile, key: str, *, primary: bool = False) -> None:
    plural = "" if file.event_count == 1 else "s"
    st.download_button(
        f"Download {file.event_count} confirmed deadline{plural} (.ics)",
        file.content,
        file_name=file.filename,
        mime="text/calendar",
        key=key,
        on_click="ignore",
        icon=":material/calendar_month:",
        type="primary" if primary else "secondary",
        width="stretch" if primary else "content",
    )
