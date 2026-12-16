"""Schedules A, B and C as tabs: a weekly calendar and the courses, with prerequisites
(US-03, 04, 09). The kept schedule's card also adds and removes courses (FR-SEL-04, US-26); once
edited, it has a tab of its own."""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

import streamlit as st

from app import service
from app.models.courses import DAYS, Section, format_time
from app.models.planning import (
    ConstraintChanges,
    CourseDetails,
    PrereqStatus,
    Schedule,
    ScheduleEdit,
    SectionGroup,
)
from app.ui import text, theme
from app.ui.panel import solved
from app.ui.session import Store, show_notice

STATUS = {
    PrereqStatus.MET: ("Prerequisites met", ":material/check_circle:"),
    PrereqStatus.UNMET: ("Prerequisites not met", ":material/cancel:"),
    PrereqStatus.NEEDS_CONFIRMATION: ("Prerequisites to confirm", ":material/warning:"),
}
NOT_VERIFIED = "Derived automatically, not verified"
EDITED_TAB = "Yours · edited"
LOSE_EDITS = "Your changes to the kept schedule will be lost."

# One color per course, in this order. Chosen to stay apart for color-blind readers, and every
# block also carries its course code.
LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
OTHER = "#888888"
HOUR_HEIGHT = 44


def show(page: Store) -> None:
    options = list(page.snapshot.candidates)
    kept = page.snapshot.active_schedule
    if not options and kept is None:
        return
    if page.outdated:
        st.warning(f"{page.outdated} Choose Find schedules to update them.")
    show_notice(page, "plan")
    names = [f"{s.label} · {s.credits:g} cr" + (" · kept" * _is_kept(page, s)) for s in options]
    if kept is not None and kept.edited:  # it no longer matches A, B or C (US-26)
        options, names = [kept, *options], [f"{EDITED_TAB} · {kept.credits:g} cr", *names]
    no_days = page.snapshot.interpretation.hard.no_days if page.snapshot.interpretation else []
    for tab, schedule in zip(st.tabs(names), options, strict=True):
        with tab:
            _option(page, schedule, no_days)


def colors(schedule: Schedule, *, dark: bool) -> dict[str, str]:
    """Each course's color, by its place in the schedule. Not reused: past eight, gray."""
    palette = DARK if dark else LIGHT
    return {
        course: palette[i] if i < len(palette) else OTHER
        for i, course in enumerate(schedule.course_ids)
    }


# --- One option --------------------------------------------------------------------------------


def _is_kept(page: Store, schedule: Schedule) -> bool:
    """By its sections, because a new schedule A is not the A the student kept (D4)."""
    kept = page.snapshot.active_schedule
    return kept is not None and (
        schedule is kept or (not kept.edited and _section_ids(kept) == _section_ids(schedule))
    )


def _section_ids(schedule: Schedule) -> set[str]:
    return {s.section_id for s in schedule.sections}


def _details(page: Store, schedule: Schedule) -> dict[str, CourseDetails]:
    if any(c not in page.details for c in schedule.course_ids):
        every = [*page.snapshot.candidates, *filter(None, [page.snapshot.active_schedule])]
        shown = dict.fromkeys(c for s in every for c in s.course_ids)
        found = service.course_details(page.session_id, list(shown))
        page.details = {d.course_id: d for d in found}
    return page.details


def _option(page: Store, schedule: Schedule, no_days: Sequence[str]) -> None:
    kept = _is_kept(page, schedule)
    title, action = st.columns([3, 1.3], vertical_alignment="center")
    with title, st.container(horizontal=True, vertical_alignment="center", gap="small"):
        name = "Your schedule" if schedule.edited else f"Schedule {schedule.label}"
        st.markdown(f"#### {name}", width="content")
        if schedule.edited:
            st.badge("Edited by you", color="blue", icon=":material/edit:")
        if kept and schedule.checked:
            st.badge("Checked" if schedule.edited else "Active", color="green",
                     icon=":material/check:")  # fmt: skip
        st.markdown(f"**{schedule.credits:g} credits**", width="content")
    with action:
        _keep(page, schedule, kept)
    for warning in schedule.warnings:  # allowed, but never shown as checked (BR-30, BR-32)
        st.markdown(f":orange[:material/warning: {text.plain(warning)}]")
    if schedule.no_longer_met:
        st.caption(f"No longer met: {text.plain('; '.join(schedule.no_longer_met))}")
    if schedule.preferences_met:
        st.caption(f"Preferences met: {text.plain(', '.join(schedule.preferences_met))}")
    if schedule.conditions:
        courses = ", ".join(c.course_id for c in schedule.conditions)
        st.caption(f"To confirm before you enroll: {courses}")
    palette = colors(schedule, dark=theme.is_dark())
    st.html(week_html(schedule, palette, no_days))
    if unscheduled := [s for s in schedule.sections if not s.meetings]:
        st.caption(f"No set time: {text.plain(', '.join(s.section_id for s in unscheduled))}")
    details = _details(page, schedule)
    card = "yours" if schedule.edited else schedule.label
    with st.container(key=f"card-{card}-courses", gap="small"):
        for index, course_id in enumerate(schedule.course_ids):
            if index:
                st.html('<div class="cp-sep"></div>')
            _course(page, schedule, details[course_id], palette[course_id], kept)
    if kept:
        _add_course(page, schedule)


def _key(schedule: Schedule) -> str:
    return "schedule-yours" if schedule.edited else f"schedule-{schedule.label}"


def _keep(page: Store, schedule: Schedule, kept: bool) -> None:
    key = _key(schedule)
    edited = page.snapshot.active_schedule is not None and page.snapshot.active_schedule.edited
    asked = st.session_state.get(f"{key}-keep-asked", False)
    if st.button(
        "This is your schedule" if kept else f"Keep Schedule {schedule.label}",
        key=f"{key}-keep",
        type="primary",
        disabled=kept,
        width="stretch",
    ):
        if edited and not asked:  # BR-34: a second click, after the warning
            st.session_state[f"{key}-keep-asked"] = True
            st.rerun()
        st.session_state.pop(f"{key}-keep-asked", None)
        saved = page.attempt("plan", lambda: service.keep_schedule(page.session_id, schedule.label))
        if saved:
            page.snapshot = saved
            page.materials_changed()
        st.rerun()
    if asked and not kept:
        st.caption(f"{LOSE_EDITS} Click again to keep Schedule {schedule.label}.")


def _edit(page: Store, action: Callable[[], ScheduleEdit]) -> None:
    """Run an add, remove or switch. Show a refusal, or read the session again."""
    edit = page.attempt("plan", action)
    if edit is None:
        return
    if edit.refused:
        page.notices["plan"] = ("error", edit.refused)
        return
    page.snapshot = None
    page.materials_changed()  # its syllabi and deadlines are hidden or shown again (DEC-51)


def _add_course(page: Store, schedule: Schedule) -> None:
    key = _key(schedule)
    kept = set(schedule.course_ids)
    choices = [c.course_id for c in page.catalog.courses if c.title and c.course_id not in kept]
    titles = {c.course_id: c.title for c in page.catalog.courses}
    with st.container(horizontal=True, vertical_alignment="bottom", key=f"{key}-add"):
        chosen = st.selectbox(
            "Add a course",
            choices,
            index=None,
            key=f"{key}-add-course",
            placeholder="Type a code or title, e.g. CS 4300",
            format_func=lambda c: f"{c} · {titles.get(c) or ''}",
        )
        add = st.button(
            "Add", key=f"{key}-add-submit", disabled=chosen is None, icon=":material/add:"
        )
        if add and chosen is not None:
            _edit(page, lambda: service.add_course(page.session_id, chosen))
            st.session_state.pop(f"{key}-add-course", None)
            st.rerun()
    st.caption(
        "Adding or removing a course checks your schedule again. CoursePilot doesn't enroll you "
        "in anything."
    )


def _course(
    page: Store, schedule: Schedule, course: CourseDetails, color: str, kept: bool = False
) -> None:
    course_id, key = course.course_id, f"{_key(schedule)}-{course.course_id}"
    times = " · ".join(_times(s) for s in schedule.sections if s.course_id == course_id)
    st.html(
        f'<div class="cp-course"><span class="cp-dot" style="background:{color}"></span><div>'
        f'<div class="cp-course-title">{html.escape(course_id)} · {html.escape(course.title)}</div>'
        f'<div class="cp-course-meta">{html.escape(times)}</div></div></div>'
    )
    for note in schedule.enrollment_notes:
        if note.course_id == course_id:
            st.markdown(text.plain(note.text))
    if course_id in schedule.solver_chosen:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge("Solver-chosen, to reach your credits", color="blue")
            pin = st.button("Pin", key=f"{key}-pin", help="Always include this course")
            drop = st.button("Exclude", key=f"{key}-exclude", help="Never include this course")
        if pin or drop:
            chosen = [course_id]
            changes = ConstraintChanges(pin=chosen) if pin else ConstraintChanges(exclude=chosen)
            with st.spinner("Finding schedules..."):
                solved(
                    page,
                    page.attempt("plan", lambda: service.apply_changes(page.session_id, changes)),
                )
            st.rerun()
    if course_id in schedule.added:
        st.badge("Added by you", color="gray")
    label, icon = STATUS[course.prereqs.status]
    with st.expander(label, icon=icon, key=f"{key}-prerequisites"):
        _prerequisites(course)
    if kept:
        _edit_controls(page, schedule, course_id, key)


def _edit_controls(page: Store, schedule: Schedule, course_id: str, key: str) -> None:
    """Remove the course, or switch its sections (US-26)."""
    with st.container(horizontal=True, gap="small"):
        with st.popover("Change sections", icon=":material/swap_horiz:", key=f"{key}-sections"):
            mine = {s.section_id for s in schedule.sections if s.course_id == course_id}
            choices = _choices(page, schedule, course_id)
            for number, choice in enumerate(choices):
                ids = [s.section_id for s in choice.sections]
                label = " + ".join(_times(s) for s in choice.sections)
                if choice.clashes_with:
                    label += f" (clashes with {', '.join(choice.clashes_with)})"
                current = set(ids) == mine
                if st.button(
                    label, key=f"{key}-section-{number}", width="stretch",
                    disabled=current or bool(choice.clashes_with),
                    help="These are your sections" if current else None,
                ):  # fmt: skip
                    _edit(page, partial(service.add_course, page.session_id, course_id, ids))
                    st.rerun()
        if st.button("Remove", key=f"{key}-remove", icon=":material/close:",
                     help="Take this course out of your schedule"):  # fmt: skip
            _edit(page, partial(service.remove_course, page.session_id, course_id))
            st.rerun()


def _choices(page: Store, schedule: Schedule, course_id: str) -> list[SectionGroup]:
    """Read once for the schedule as it is: the popover's content runs on every page run."""
    marker = (course_id, frozenset(_section_ids(schedule)))
    if marker not in page.choices:
        found = page.attempt("plan", lambda: service.course_groups(page.session_id, course_id))
        page.choices[marker] = found or []
    return page.choices[marker]


def _times(section: Section) -> str:
    meetings = ", ".join(
        f"{'/'.join(m.days)} {format_time(m.start)} to {format_time(m.end)}"
        for m in section.meetings
    )
    number = section.section_id.rpartition("-")[2]
    return f"{section.component} {number}: {meetings or 'no set time'}"


def _prerequisites(course: CourseDetails) -> None:
    found = course.prereqs
    source = text.plain(found.source_text) or "The catalog gives no prerequisite text."
    st.markdown(f"**Catalog text:** {source}")
    if found.rule_text:
        st.markdown(f"**Rule:** {text.plain(found.rule_text)}")
    if course.rule_uncertain:
        # Not a badge: a badge is cut off in a narrow card.
        st.markdown(f":orange[:material/help: {NOT_VERIFIED}]")
    st.caption(f"Why: {text.plain(found.reason)}")


def week_blocks(schedule: Schedule) -> list[dict[str, Any]]:
    """One block for each meeting on each day, with times as hours."""
    return [
        {
            "course": section.course_id,
            "kind": section.component,
            "day": day,
            "start": meeting.start.hour + meeting.start.minute / 60,
            "end": meeting.end.hour + meeting.end.minute / 60,
            "time": f"{format_time(meeting.start)} to {format_time(meeting.end)}",
            "section": section.section_id,
        }
        for section in schedule.sections
        for meeting in section.meetings
        for day in meeting.days
    ]


# --- Weekly calendar ---------------------------------------------------------------------------


def week_html(schedule: Schedule, palette: dict[str, str], no_days: Sequence[str]) -> str:
    """The week as positioned blocks. Every text in it is escaped."""
    blocks = week_blocks(schedule)
    days = [d for d in DAYS if d not in ("Sat", "Sun") or any(b["day"] == d for b in blocks)]
    first, last = hours(blocks)
    height = (last - first) * HOUR_HEIGHT
    grid = f"grid-template-columns: 52px repeat({len(days)}, minmax(0, 1fr))"
    cells = ["<div></div>"] + [f'<div class="cp-week-day">{d}</div>' for d in days]
    labels = "".join(
        f'<span style="top:{(h - first) * HOUR_HEIGHT}px">{_hour(h)}</span>'
        for h in range(first, last + 1, 2)
    )
    cells.append(f'<div class="cp-week-hours" style="height:{height}px">{labels}</div>')
    lines = (
        f"background: repeating-linear-gradient(to bottom, transparent 0 {HOUR_HEIGHT * 2 - 1}px,"
        f" var(--cp-border-soft) {HOUR_HEIGHT * 2 - 1}px {HOUR_HEIGHT * 2}px)"
    )
    for day in days:
        todays = [b for b in blocks if b["day"] == day]
        if not todays and day in no_days:
            cells.append(
                f'<div class="cp-week-col cp-week-free" style="height:{height}px">'
                "<span>Kept free</span></div>"
            )
            continue
        inner = "".join(_block(b, first, palette.get(b["course"], OTHER)) for b in todays)
        cells.append(f'<div class="cp-week-col" style="height:{height}px;{lines}">{inner}</div>')
    alt = f"Weekly calendar of schedule {schedule.label}. The list below has the times."
    return (
        f'<div class="cp-week" role="img" aria-label="{alt}">'
        f'<div class="cp-week-grid" style="{grid}">{"".join(cells)}</div></div>'
    )


def hours(blocks: list[dict[str, Any]]) -> tuple[int, int]:
    """The first and last hour shown: at least 8 AM to 6 PM, more if a block needs it."""
    if not blocks:
        return 8, 18
    first = min(8, int(min(b["start"] for b in blocks)))
    last = max(18, -int(-max(b["end"] for b in blocks) // 1))
    return first, last


def _hour(hour: int) -> str:
    return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"


def _block(block: dict[str, Any], first: int, color: str) -> str:
    top = (block["start"] - first) * HOUR_HEIGHT
    height = max(22.0, (block["end"] - block["start"]) * HOUR_HEIGHT - 2)
    fill = f"color-mix(in srgb, {color} var(--cp-block-mix), var(--cp-surface))"
    edge = f"color-mix(in srgb, {color} 35%, transparent)"
    time = block["time"].replace(" to ", "–")
    title = html.escape(f"{block['section']}, {block['kind']}, {block['time']}")
    return (
        f'<div class="cp-block" title="{title}" style="top:{top:.1f}px;height:{height:.1f}px;'
        f'background:{fill};box-shadow:inset 0 0 0 1px {edge}">'
        f"<b>{html.escape(block['course'])}</b><br>{html.escape(time)}</div>"
    )
