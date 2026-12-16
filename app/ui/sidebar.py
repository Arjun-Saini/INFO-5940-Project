"""The sidebar (DEC-40): pages, completed courses (US-01), the kept schedule (US-09), uploads
(US-11) and the theme. The longer parts open in popovers, so the sidebar stays short."""

from __future__ import annotations

from typing import Literal

import streamlit as st

from app import service
from app.ui import account, text, theme
from app.ui.session import Store, seed, show_notice, store

RECORD_CHANGED = "Your completed courses changed after these schedules were made."
PageName = Literal["plan", "deadlines", "traces"]
# Filled in by chat.py, which makes the pages.
PAGES: dict[PageName, st.Page] = {}
LINKS: tuple[tuple[PageName, str, str], ...] = (
    ("plan", "Plan", ":material/calendar_month:"),
    ("deadlines", "Deadlines", ":material/event_available:"),
    ("traces", "Traces", ":material/monitoring:"),
)


def show(page: Store, active: PageName) -> None:
    with st.sidebar:
        theme.sidebar_brand()
        _links(active)
        with st.popover(
            "Completed",
            icon=":material/school:",
            key="rail-record",
            help="Courses you've already passed, for prerequisite checks",
        ):
            show_notice(page, "sidebar")
            st.markdown("##### Courses you've completed")
            st.caption(
                "CoursePilot checks prerequisites against this list. You can change it any "
                "time; schedules made before the change are marked as outdated."
            )
            _completed(page)
            _equivalents(page)
        with st.popover(
            "Syllabi",
            icon=":material/description:",
            key="rail-courses",
            help="Your kept courses and their syllabus PDFs",
        ):
            st.caption(
                "Upload the syllabus of a course you're taking. Then ask about it in the chat, "
                "for example *When is Homework 3 due?*, or check its dates in Deadlines."
            )
            _my_courses(page)
            _upload(page)
        account.rail(page)
        _themes()


def show_signed_out(active: PageName) -> None:
    """The rail on the sign-in screen: pages and themes work; the record and the syllabi wait for
    a session to save to."""
    later = "Sign in or continue as a guest first"
    with st.sidebar:
        theme.sidebar_brand()
        _links(active)
        st.button("Completed", icon=":material/school:", key="rail-record-off", disabled=True,
                  help=later)  # fmt: skip
        st.button("Syllabi", icon=":material/description:", key="rail-courses-off",
                  disabled=True, help=later)  # fmt: skip
        _themes()


def _links(active: PageName) -> None:
    for name, label, icon in LINKS:
        if name not in PAGES:
            continue
        if name == active:
            with st.container(key="rail-current"):
                st.page_link(PAGES[name], label=label, icon=icon)
        else:
            st.page_link(PAGES[name], label=label, icon=icon)


def _themes() -> None:
    chosen = theme.current()
    with st.container(key="rail-themes", gap="small"):
        st.html('<div class="cp-rail-label">THEME</div>')
        with st.container(key="rail-theme-row", horizontal=True, gap="small"):
            for name in theme.NAMES:
                st.button(
                    theme.SHORT[name],
                    icon=theme.ICONS[name],
                    key=f"theme-{theme.SHORT[name].lower()}",
                    type="primary" if name == chosen else "secondary",
                    help=f"{name} theme",
                    on_click=theme.choose,
                    args=[name],
                )


def _save_record(page: Store, completed: list[str], equivalents: list[str]) -> bool:
    saved = page.attempt(
        "sidebar",
        lambda: service.set_completed_courses(page.session_id, completed, equivalents),
    )
    if saved is None:
        return False
    page.snapshot = saved
    if saved.candidates:
        page.outdated = RECORD_CHANGED
    return True


def _completed(page: Store) -> None:
    titles = {c.course_id: c.title for c in page.catalog.courses}
    saved = page.snapshot.completed_courses
    seed("completed", saved, {"completed-courses": saved})

    def save() -> None:
        page = store()
        chosen = st.session_state["completed-courses"]
        if not _save_record(page, chosen, page.snapshot.reported_equivalents):
            st.session_state["completed-courses"] = page.snapshot.completed_courses

    st.multiselect(
        "Add a Cornell course you've passed",
        list(titles),
        format_func=lambda c: f"{c} {titles[c]}" if titles.get(c) else c,
        key="completed-courses",
        on_change=save,
        placeholder="Type a code or title, e.g. CS 2110",
        select_all=False,  # otherwise Enter picks every match instead of the first
        help="Type to search, then pick the course. It's saved right away. Remove one with its ×.",
    )


def _equivalents(page: Store) -> None:
    def add() -> None:
        page, entry = store(), st.session_state["equivalent-text"].strip()
        known = page.snapshot.reported_equivalents
        if entry and _save_record(page, page.snapshot.completed_courses, [*known, entry]):
            st.session_state["equivalent-text"] = ""

    def remove(index: int) -> None:
        page = store()
        rest = [e for i, e in enumerate(page.snapshot.reported_equivalents) if i != index]
        _save_record(page, page.snapshot.completed_courses, rest)

    with st.expander(
        "Add a course from another school", expanded=bool(page.snapshot.reported_equivalents)
    ):
        st.caption(
            "Transfer or other courses that aren't in the list. CoursePilot can't verify these, so "
            "they never count as completed."
        )
        for index, entry in enumerate(page.snapshot.reported_equivalents):
            with st.container(border=True):
                st.badge("Unverified", color="orange", icon=":material/help:")
                st.markdown(text.plain(entry))
                st.button("Remove", key=f"equivalent-remove-{index}", on_click=remove, args=[index])
        st.text_input(
            "Course and what it's equivalent to",
            key="equivalent-text",
            placeholder="Java OOP (community college), equivalent to CS 2110",
        )
        st.button("Add", key="equivalent-add", on_click=add)


def _my_courses(page: Store) -> None:
    st.markdown("##### Your courses")
    kept = page.snapshot.active_schedule
    if kept is None:
        st.info(
            "Keep a schedule first. Syllabi belong to the courses of the schedule you keep:\n\n"
            "1. Ask for a plan in the chat, for example *2 ML electives, no Fridays*.\n"
            "2. Pick Schedule A, B or C and click **Keep Schedule**.\n\n"
            "Its courses then appear here, each with a place to upload its syllabus.",
            icon=":material/lock:",
        )
        return
    for course_id in kept.course_ids:
        st.markdown(f"**{course_id}** {text.plain(page.title(course_id))}")
    st.caption(
        f"{kept.credits:g} credits · CoursePilot doesn't enroll you in anything. "
        "To add or remove a course, use your schedule's card on the Plan page."
    )


def _upload(page: Store) -> None:
    show_notice(page, "upload")
    kept = page.snapshot.active_schedule
    if kept is None:
        return  # _my_courses says what to do first
    st.markdown("##### Upload a syllabus")
    for listed in page.documents:
        pages = "1 page" if listed.page_count == 1 else f"{listed.page_count} pages"
        st.caption(f"{listed.course_id}: {text.plain(listed.filename)}, {pages}")
    course_id = st.selectbox("Which course is it for?", kept.course_ids, key="upload-course")
    file = st.file_uploader("Syllabus (PDF with text, up to 20 MB)", type="pdf", key="upload-file")
    if (
        st.button("Add document", key="upload-submit", disabled=file is None, width="stretch")
        and file
        and course_id
    ):
        with st.spinner("Reading the document..."):
            name, data = file.name, file.getvalue()
            document = page.attempt(
                "upload", lambda: service.upload_document(page.session_id, course_id, name, data)
            )
            if document:
                page.materials_changed()
                page.notices["upload"] = (
                    "success",
                    f"You already uploaded this file for {course_id}."
                    if document.already_uploaded
                    else f"Added {document.filename} for {course_id}. Ask about it in the chat, or "
                    "open Deadlines.",
                )
        st.rerun()
