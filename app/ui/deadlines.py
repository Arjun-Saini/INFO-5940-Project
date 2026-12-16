"""The Deadline review page: check, correct and confirm deadlines, then export (US-14, US-15)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

import streamlit as st

from app import service
from app.models.events import EventEdit, EventStatus, IcsFile, ReviewRow
from app.models.materials import DocumentMeta
from app.ui import guide, text, theme, week
from app.ui.conversation import download, source, source_heading
from app.ui.session import Store, seed, show_notice

Color = Literal["green", "orange", "gray"]
STATUS: dict[EventStatus, tuple[str, Color]] = {
    EventStatus.AWAITING_REVIEW: ("Awaiting review", "gray"),
    EventStatus.CONFIRMED: ("Confirmed", "green"),
    EventStatus.CONFLICT: ("Conflict", "orange"),
    EventStatus.TBD: ("To be decided", "orange"),
}


def show(page: Store) -> None:
    head, export = st.columns([3, 1.5], vertical_alignment="bottom")
    with head:
        theme.page_header(
            "Course documents",
            "Deadline review",
            "Every date found in your syllabi, with the sentence it came from. Confirm the "
            "ones that are right, change the ones that aren't, then download the confirmed "
            "ones as an .ics file to import into Google Calendar or Apple Calendar. Deadlines "
            "change: add your own, remove dropped ones, or change a date after an extension.",
        )
    show_notice(page, "deadlines")
    kept = page.snapshot.active_schedule is not None
    if kept:
        with export:
            _add(page)
    if not page.documents:
        st.info(
            "Upload a syllabus first: open Syllabi in the left bar. Its deadlines appear here.",
            icon=":material/info:",
        )
        if kept:
            _own(page)
            _removed(page)
        guide.show(page, "Getting here")
        return
    week.show(page)
    _own(page)
    names = {d.document_id: f"{d.course_id} · {d.filename}" for d in page.documents}
    summary, picker = st.columns([3, 2], vertical_alignment="bottom")
    with picker:
        chosen = st.selectbox(
            "Document", list(names), format_func=names.__getitem__, key="deadlines-document"
        )
    document = next((d for d in page.documents if d.document_id == chosen), page.documents[0])
    if not document.deadlines_extracted:
        _find(page, document)
        return
    rows = _rows(page, document)
    with export:
        _export(page)
    with summary:
        shown = _filter(rows)
    _week_one(page, document)
    if not rows:
        st.info("I found no deadlines in this document.")
    elif not shown:
        st.caption("Nothing here. Choose All to see every deadline.")
    for row in shown:
        with st.container(key=f"card-deadline-{row.event.event_id}"):
            _row(page, document, row)
    _removed(page)


FILTERS = {"all": "All", "open": "Need you", "done": "Confirmed"}


def _filter(rows: list[ReviewRow]) -> list[ReviewRow]:
    """Counts, which double as a filter."""
    done = [r for r in rows if r.event.status is EventStatus.CONFIRMED]
    open_ = [r for r in rows if r.event.status is not EventStatus.CONFIRMED]
    counts = {"all": len(rows), "open": len(open_), "done": len(done)}
    chosen = st.segmented_control(
        "Show",
        list(FILTERS),
        format_func=lambda k: f"{FILTERS[k]} · {counts[k]}",
        default="all",
        key="deadlines-filter",
        label_visibility="collapsed",
    )
    return {"open": open_, "done": done}.get(chosen or "all", rows)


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
        download(page.export, "deadlines-export", primary=True)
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
    what, due, actions = st.columns([3, 2.6, 2.2], vertical_alignment="center")
    with what:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.badge(text.plain(document.course_id), color="primary")
            st.markdown(f"**{text.plain(event.assignment)}**", width="content")
        st.caption(f"Syllabus says: {text.plain(event.original_wording)}")
    with due:
        st.html('<div class="cp-field-label">Date and time</div>')
        with st.container(key=f"date-{event.event_id}"):
            st.markdown(text.plain(text.when(event.interpreted)))
        if why := _why(row):
            st.caption(why)
    with actions:
        label, color = STATUS[event.status]
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            st.badge(label, color=color)
            if row.needs_attention:
                st.badge("Needs attention", color="orange", icon=":material/warning:")
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            _actions(page, row)
    _passage(row, f"deadline-{event.event_id}")
    for rival in _rivals(page, document, row):
        _rival(page, rival)


def _passage(row: ReviewRow, key: str) -> None:
    """Exactly where the date comes from: its lines, with the date and the assignment's name in
    bold. The whole passage stays one click away."""
    event, cited = row.event, row.source
    if cited is None:
        return
    exact = text.excerpt(cited.text, event.original_wording, also=event.assignment)
    if exact:
        with st.container(key=f"quote-{key}"):
            st.caption(source_heading(cited))
            st.markdown(exact)
    with st.expander("Whole passage" if exact else "Source passage", key=f"{key}-source"):
        source(cited)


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
    with st.popover("Remove", key=f"{key}-remove-menu", icon=":material/delete:"):
        _remover(page, row, key)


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
    st.caption("Got an extension, or did the instructor move it? Enter the new date.")
    if row.event.status is EventStatus.CONFIRMED and not row.event.is_students:
        st.caption("You'll need to confirm the new date again.")
    if st.button("Save date", key=f"{key}-save", disabled=day is None) and isinstance(day, date):
        value = datetime.combine(day, at, text.NEW_YORK) if at else day
        _change(page, row, EventEdit(action="edit", interpreted=value))


def _remover(page: Store, row: ReviewRow, key: str) -> None:
    st.markdown(f"**Remove {text.plain(row.event.assignment)}?**")
    st.caption(
        "It leaves the review, the calendar file and the week ahead. You can restore it from "
        "Removed deadlines at the bottom of this page."
    )
    reason = st.text_input(
        "Why (optional)", key=f"{key}-remove-reason", placeholder="Dropped by the instructor"
    )
    if st.button("Remove deadline", key=f"{key}-remove", type="primary"):
        page.attempt(
            "deadlines",
            lambda: service.remove_deadline(page.session_id, row.event.event_id, reason),
        )
        page.materials_changed()
        st.rerun()


# --- The student's own deadlines, and removed ones ---------------------------------------------


def _add(page: Store) -> None:
    kept = page.snapshot.active_schedule
    if kept is None:
        return
    with (
        st.popover(
            "Add a deadline", icon=":material/add:", key="deadline-add-menu", width="stretch"
        ),
        st.form("deadline-add-form", border=False, clear_on_submit=True),
    ):
        st.markdown("**Add a deadline**")
        st.caption("For one that isn't in a syllabus, such as a new quiz or a moved exam.")
        course = st.selectbox("Course", kept.course_ids, key="deadline-add-course")
        name = st.text_input(
            "What is due", key="deadline-add-name", placeholder="Quiz 5", max_chars=100
        )
        day = st.date_input("Date", value=None, key="deadline-add-date")
        at = st.time_input(
            "Time (Eastern). Leave empty for all day", value=None, key="deadline-add-time",
            step=60, format="12h",
        )  # fmt: skip
        note = st.text_input(
            "Note (optional)", key="deadline-add-note", max_chars=300,
            placeholder="Announced in lecture on Dec 1",
        )  # fmt: skip
        if st.form_submit_button("Add deadline", type="primary"):
            if not isinstance(day, date) or not name.strip():
                page.notices["deadlines"] = ("error", "Give the deadline a name and a date.")
            else:
                when = datetime.combine(day, at, text.NEW_YORK) if at else day
                added = page.attempt(
                    "deadlines",
                    lambda: service.add_deadline(page.session_id, course, name, when, note),
                )
                if added:
                    page.notices["deadlines"] = (
                        "success",
                        f"Added {added.event.assignment} for {added.event.course_id}.",
                    )
            page.materials_changed()
            st.rerun()


def _own(page: Store) -> None:
    rows = page.attempt("deadlines", lambda: service.own_deadlines(page.session_id)) or []
    if not rows:
        return
    st.markdown("##### Added by you")
    for row in rows:
        with st.container(key=f"card-deadline-{row.event.event_id}"):
            _own_row(page, row)


def _own_row(page: Store, row: ReviewRow) -> None:
    event, key = row.event, f"deadline-{row.event.event_id}"
    what, due, actions = st.columns([3, 2.6, 2.2], vertical_alignment="center")
    with what:
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.badge(text.plain(event.course_id), color="primary")
            st.markdown(f"**{text.plain(event.assignment)}**", width="content")
        st.caption(f"Note: {text.plain(event.note)}" if event.note else "Added by you")
    with due:
        st.html('<div class="cp-field-label">Date and time</div>')
        with st.container(key=f"date-{event.event_id}"):
            st.markdown(text.plain(text.when(event.interpreted)))
    with actions:
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            st.badge("Added by you", color="blue", icon=":material/person:")
        with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
            with st.popover("Change date", key=f"{key}-edit"):
                _editor(page, row, key)
            with st.popover("Remove", key=f"{key}-remove-menu", icon=":material/delete:"):
                _remover(page, row, key)


def _removed(page: Store) -> None:
    gone = page.attempt("deadlines", lambda: service.removed_deadlines(page.session_id)) or []
    if not gone:
        return
    with st.expander(f"Removed deadlines ({len(gone)})", key="deadlines-removed"):
        for event in gone:
            line, button = st.columns([4, 1], vertical_alignment="center")
            line.markdown(
                f"**{text.plain(event.course_id)} {text.plain(event.assignment)}**, "
                f"{text.plain(text.when(event.interpreted))}"
            )
            if button.button("Restore", key=f"deadline-{event.event_id}-restore"):
                _restore(page, event.event_id)


def _restore(page: Store, event_id: str) -> None:
    page.attempt("deadlines", lambda: service.restore_deadline(page.session_id, event_id))
    page.materials_changed()
    st.rerun()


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
            f"**{text.plain(rival.source.document if rival.source else 'You')}** says "
            f"{text.plain(event.original_wording)}: "
            f"**{text.plain(text.when(event.interpreted))}**"
        )
        _passage(rival, f"deadline-{event.event_id}-rival")
        if st.button("Use this date instead", key=f"deadline-{event.event_id}-rival-pick"):
            _change(page, rival, EventEdit(action="pick"))
