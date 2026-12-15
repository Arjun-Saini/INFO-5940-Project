"""The sidebar: completed courses (US-01), the kept schedule (US-09) and uploads (US-11)."""

from __future__ import annotations

import streamlit as st

from app import service
from app.ui import text
from app.ui.session import Store, seed, show_notice, store

RECORD_CHANGED = "Your completed courses changed after these schedules were made."


def show(page: Store) -> None:
    with st.sidebar:
        st.caption(f"Courses for {text.plain(page.catalog.term)}")
        show_notice(page, "sidebar")
        _completed(page)
        _equivalents(page)
        _my_courses(page)
        _upload(page)


def show_courses(page: Store) -> None:
    with st.sidebar:
        st.caption(f"Courses for {text.plain(page.catalog.term)}")
        _my_courses(page)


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
        "Completed courses",
        list(titles),
        format_func=lambda c: f"{c} {titles[c]}" if titles.get(c) else c,
        key="completed-courses",
        on_change=save,
        placeholder="Search by code or title",
        select_all=False,  # otherwise Enter picks every match instead of the first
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

    with st.expander("Courses from elsewhere", expanded=bool(page.snapshot.reported_equivalents)):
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
    st.subheader("My courses")
    kept = page.snapshot.active_schedule
    if kept is None:
        st.caption("Keep a schedule to see its courses here.")
        return
    for course_id in kept.course_ids:
        st.markdown(f"**{course_id}** {text.plain(page.title(course_id))}")
    st.caption(f"{kept.credits:g} credits. CoursePilot doesn't enroll you in anything.")


def _upload(page: Store) -> None:
    st.subheader("Course documents")
    show_notice(page, "upload")
    kept = page.snapshot.active_schedule
    if kept is None:
        st.caption("Keep a schedule first, then upload a syllabus for one of its courses.")
        return
    course_id = st.selectbox("Course", kept.course_ids, key="upload-course")
    file = st.file_uploader("Syllabus (PDF with text, up to 20 MB)", type="pdf", key="upload-file")
    if st.button("Add document", key="upload-submit", disabled=file is None) and file and course_id:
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
                    "open Deadline review.",
                )
        st.rerun()
    for document in page.documents:
        pages = "1 page" if document.page_count == 1 else f"{document.page_count} pages"
        st.caption(f"{document.course_id}: {text.plain(document.filename)}, {pages}")
