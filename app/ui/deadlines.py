"""The Deadline review page: check, correct and confirm deadlines, then export (US-14, US-15)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

import streamlit as st

from app import service
from app.models.events import EventEdit, EventStatus, IcsFile, ReviewRow
from app.models.materials import DocumentMeta
from app.ui import text
from app.ui.conversation import download, source
from app.ui.session import Store, seed, show_notice

Color = Literal["green", "orange", "gray"]
STATUS: dict[EventStatus, tuple[str, Color]] = {
    EventStatus.AWAITING_REVIEW: ("Awaiting review", "gray"),
    EventStatus.CONFIRMED: ("Confirmed", "green"),
    EventStatus.CONFLICT: ("Conflict", "orange"),
    EventStatus.TBD: ("To be decided", "orange"),
}


def show(page: Store) -> None:
    st.header("Deadline review")
    show_notice(page, "deadlines")
    if not page.documents:
        st.info("Upload a syllabus on the Plan and ask page first. Its deadlines appear here.")
        return
    names = {d.document_id: f"{d.course_id}: {d.filename}" for d in page.documents}
    chosen = st.selectbox(
        "Document", list(names), format_func=names.__getitem__, key="deadlines-document"
    )
    document = next((d for d in page.documents if d.document_id == chosen), page.documents[0])
    if not document.deadlines_extracted:
        _find(page, document)
        return
    rows = _rows(page, document)
    _export(page)
    _week_one(page, document)
    if not rows:
        st.info("I found no deadlines in this document.")
    for row in rows:
        with st.container(border=True, key=f"deadline-{row.event.event_id}"):
            _row(page, document, row)


def _find(page: Store, document: DocumentMeta) -> None:
    st.write("This document hasn't been searched for deadlines yet. It takes up to a minute.")
    if st.button("Find deadlines", type="primary", key="deadlines-find"):
        with st.spinner("Looking for deadlines..."):
            _load(page, document)
        st.rerun()


def _load(page: Store, document: DocumentMeta) -> None:
    found = page.attempt(
        "deadlines", lambda: service.open_deadline_review(page.session_id, document.document_id)
    )
    if found is not None:
        page.materials_changed()
        page.reviews[document.document_id] = found


def _rows(page: Store, document: DocumentMeta) -> list[ReviewRow]:
    if document.document_id not in page.reviews:
        page.reviews[document.document_id] = service.open_deadline_review(
            page.session_id, document.document_id
        )
    return page.reviews[document.document_id]


def _change(page: Store, row: ReviewRow, edit: EventEdit) -> None:
    """Other rows can change too, in any document of the course, so all are read again (D8)."""
    page.attempt(
        "deadlines", lambda: service.update_event(page.session_id, row.event.event_id, edit)
    )
    page.materials_changed()
    st.rerun()


# --- Above the rows ----------------------------------------------------------------------------


def _export(page: Store) -> None:
    if page.export is None:
        page.export = service.export_calendar(page.session_id)
    if isinstance(page.export, IcsFile):
        download(page.export, "deadlines-export")
        st.caption("Includes the confirmed deadlines of all your current courses.")
    else:
        st.caption(text.plain(page.export.reason))


def _week_one(page: Store, document: DocumentMeta) -> None:
    course_id = document.course_id
    with st.expander(f"Week 1 of {course_id}", key="deadlines-week-one"):
        st.write(
            "Wording such as Week 6 is counted from the first week of the term. If this course "
            "starts in another week, choose any day in its Week 1. Confirmed deadlines don't move."
        )
        day = st.date_input("A day in Week 1", value=None, key=f"deadlines-anchor-{course_id}")
        save = st.button("Recalculate dates", key="deadlines-anchor-save", disabled=day is None)
        if save and isinstance(day, date):
            page.attempt(
                "deadlines", lambda: service.set_anchor_override(page.session_id, course_id, day)
            )
            page.materials_changed()
            st.rerun()


# --- One deadline ------------------------------------------------------------------------------


def _row(page: Store, document: DocumentMeta, row: ReviewRow) -> None:
    event = row.event
    what, due, actions = st.columns([3, 2, 2])
    with what:
        st.markdown(f"**{text.plain(event.assignment)}**")
        st.markdown(f"Syllabus says: {text.plain(event.original_wording)}")
    with due:
        st.markdown(f"**{text.plain(text.when(event.interpreted))}**")
        label, color = STATUS[event.status]
        with st.container(horizontal=True):
            st.badge(label, color=color)
            if row.needs_attention:
                st.badge("Needs attention", color="orange", icon=":material/warning:")
        st.caption(_why(row))
    with actions:
        _actions(page, row)
    with st.expander("Source passage", key=f"deadline-{event.event_id}-source"):
        source(row.source)
    for rival in _rivals(page, document, row):
        _rival(page, rival)


def _why(row: ReviewRow) -> str:
    """Why a row needs attention, in words."""
    event = row.event
    if row.conflicts_with or event.status is EventStatus.CONFLICT:
        return "Another source gives a different date. Choose which one is right."
    if event.status is EventStatus.TBD:
        return "The document gives no date that I could read. Enter one to confirm this."
    if row.needs_attention:
        return "Counted from the term's first week. Check that it's right for this course."
    return ""


def _actions(page: Store, row: ReviewRow) -> None:
    event, key = row.event, f"deadline-{row.event.event_id}"
    if row.conflicts_with or event.status is EventStatus.CONFLICT:
        if st.button("Use this date", key=f"{key}-pick", type="primary"):
            _change(page, row, EventEdit(action="pick"))
    elif event.status is not EventStatus.CONFIRMED:
        no_date = event.interpreted is None
        if st.button(
            "Confirm",
            key=f"{key}-confirm",
            type="primary",
            disabled=no_date,
            help="Enter a date before confirming." if no_date else None,
        ):
            _change(page, row, EventEdit(action="confirm"))
    with st.popover("Change date", key=f"{key}-edit"):
        _editor(page, row, key)


def _editor(page: Store, row: ReviewRow, key: str) -> None:
    current = row.event.interpreted
    local = current.astimezone(text.NEW_YORK) if isinstance(current, datetime) else None
    seed(
        key,
        current,
        {f"{key}-date": local.date() if local else current, f"{key}-time": local and local.time()},
    )
    day = st.date_input("Date", value=None, key=f"{key}-date")
    at = st.time_input(
        "Time (Eastern). Leave empty for all day",
        value=None,
        key=f"{key}-time",
        step=60,
        format="12h",
    )
    if row.event.status is EventStatus.CONFIRMED:
        st.caption("You'll need to confirm the new date again.")
    if st.button("Save date", key=f"{key}-save", disabled=day is None) and isinstance(day, date):
        value = datetime.combine(day, at, text.NEW_YORK) if at else day
        _change(page, row, EventEdit(action="edit", interpreted=value))


# --- Conflicts ---------------------------------------------------------------------------------


def _rivals(page: Store, document: DocumentMeta, row: ReviewRow) -> list[ReviewRow]:
    """The other dates for the same deadline. They can be in another document of the course."""
    if not row.conflicts_with:
        return []
    related = [
        d for d in page.documents if d.course_id == document.course_id and d.deadlines_extracted
    ]
    known = {r.event.event_id: r for d in related for r in _rows(page, d)}
    return [known[event_id] for event_id in row.conflicts_with if event_id in known]


def _rival(page: Store, rival: ReviewRow) -> None:
    event = rival.event
    with st.container(border=True):
        st.markdown(
            f"**{text.plain(rival.source.document)}** says {text.plain(event.original_wording)}: "
            f"**{text.plain(text.when(event.interpreted))}**"
        )
        with st.expander("Source passage", key=f"deadline-{event.event_id}-rival-source"):
            source(rival.source)
        if st.button("Use this date instead", key=f"deadline-{event.event_id}-rival-pick"):
            _change(page, rival, EventEdit(action="pick"))
