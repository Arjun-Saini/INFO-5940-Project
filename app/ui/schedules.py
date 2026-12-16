"""Schedules A, B and C as tabs: a weekly calendar and the courses, with prerequisites
(US-03, 04, 09)."""

from __future__ import annotations

import html
from collections.abc import Sequence
from typing import Any

import streamlit as st

from app import service
from app.models.courses import DAYS, Section, format_time
from app.models.planning import ConstraintChanges, CourseDetails, PrereqStatus, Schedule
from app.ui import text, theme
from app.ui.panel import solved
from app.ui.session import Store

STATUS = {
    PrereqStatus.MET: ("Prerequisites met", ":material/check_circle:"),
    PrereqStatus.UNMET: ("Prerequisites not met", ":material/cancel:"),
    PrereqStatus.NEEDS_CONFIRMATION: ("Prerequisites to confirm", ":material/warning:"),
}
NOT_VERIFIED = "Derived automatically, not verified"

# One color per course, in this order. Chosen to stay apart for color-blind readers, and every
# block also carries its course code.
LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
OTHER = "#888888"
HOUR_HEIGHT = 44


def show(page: Store) -> None:
    options = page.snapshot.candidates
    if not options:
        return
    if page.outdated:
        st.warning(f"{page.outdated} Choose Find schedules to update them.")
    names = [f"{s.label} · {s.credits:g} cr" + (" · kept" * _is_kept(page, s)) for s in options]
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
    return kept is not None and _section_ids(kept) == _section_ids(schedule)


def _section_ids(schedule: Schedule) -> set[str]:
    return {s.section_id for s in schedule.sections}


def _details(page: Store, schedule: Schedule) -> dict[str, CourseDetails]:
    if any(c not in page.details for c in schedule.course_ids):
        shown = dict.fromkeys(c for s in page.snapshot.candidates for c in s.course_ids)
        found = service.course_details(page.session_id, list(shown))
        page.details = {d.course_id: d for d in found}
    return page.details


def _option(page: Store, schedule: Schedule, no_days: Sequence[str]) -> None:
    kept = _is_kept(page, schedule)
    title, action = st.columns([3, 1.3], vertical_alignment="center")
    with title, st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"#### Schedule {schedule.label}", width="content")
        if kept:
            st.badge("Active", color="green", icon=":material/check:")
        st.markdown(f"**{schedule.credits:g} credits**", width="content")
    with action:
        _keep(page, schedule, kept)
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
    with st.container(key=f"card-{schedule.label}-courses", gap="small"):
        for index, course_id in enumerate(schedule.course_ids):
            if index:
                st.html('<div class="cp-sep"></div>')
            _course(page, schedule, details[course_id], palette[course_id])


def _keep(page: Store, schedule: Schedule, kept: bool) -> None:
    if st.button(
        "This is your schedule" if kept else f"Keep Schedule {schedule.label}",
        key=f"schedule-{schedule.label}-keep",
        type="primary",
        disabled=kept,
        width="stretch",
    ):
        saved = page.attempt("plan", lambda: service.keep_schedule(page.session_id, schedule.label))
        if saved:
            page.snapshot = saved
            page.materials_changed()
        st.rerun()


def _course(page: Store, schedule: Schedule, course: CourseDetails, color: str) -> None:
    course_id, key = course.course_id, f"schedule-{schedule.label}-{course.course_id}"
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
    label, icon = STATUS[course.prereqs.status]
    with st.expander(label, icon=icon, key=f"{key}-prerequisites"):
        _prerequisites(course)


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
