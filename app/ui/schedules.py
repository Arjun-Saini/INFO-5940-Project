"""Schedules A, B and C side by side, with prerequisites and a weekly calendar (US-03, 04, 09)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from app import service
from app.models.courses import DAYS, Section, format_time
from app.models.planning import ConstraintChanges, CourseDetails, PrereqStatus, Schedule
from app.ui import text
from app.ui.panel import solved
from app.ui.session import Store, seed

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
    is_open = page.focus == "plan"
    labels = " and ".join(", ".join(s.label for s in options).rsplit(", ", 1))
    name = f"Schedules {labels}" if len(options) > 1 else "Schedule A"
    with st.expander(
        f"**{name}**", expanded=is_open, key=f"schedules-{is_open}-{len(page.history)}"
    ):
        if page.outdated:
            st.warning(f"{page.outdated} Choose Find schedules to update them.")
        for column, schedule in zip(st.columns(3), options, strict=False):
            with column, st.container(border=True, gap="small"):
                _card(page, schedule)
        _week(options)


# --- Cards -------------------------------------------------------------------------------------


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


def _card(page: Store, schedule: Schedule) -> None:
    kept = _is_kept(page, schedule)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown(f"#### Schedule {schedule.label}", width="content")
        if kept:
            st.badge("Active", color="green", icon=":material/check:")
    st.markdown(f"**{schedule.credits:g} credits**")
    if schedule.preferences_met:
        st.markdown(f"Preferences met: {text.plain(', '.join(schedule.preferences_met))}")
    if schedule.conditions:
        courses = ", ".join(c.course_id for c in schedule.conditions)
        st.markdown(f"To confirm before you enroll: {courses}")
    _keep(page, schedule, kept)
    details = _details(page, schedule)
    for course_id in schedule.course_ids:
        with st.container(gap="xsmall"):
            _course(page, schedule, details[course_id])


def _keep(page: Store, schedule: Schedule, kept: bool) -> None:
    if st.button(
        "This is your schedule" if kept else "Keep this schedule",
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


def _course(page: Store, schedule: Schedule, course: CourseDetails) -> None:
    course_id, key = course.course_id, f"schedule-{schedule.label}-{course.course_id}"
    st.markdown(f"**{course_id}** {text.plain(course.title)}")
    st.caption("  \n".join(_times(s) for s in schedule.sections if s.course_id == course_id))
    for note in schedule.enrollment_notes:
        if note.course_id == course_id:
            st.markdown(text.plain(note.text))
    if course_id in schedule.solver_chosen:
        st.badge("Solver-chosen, to reach your credits", color="blue")
        with st.container(horizontal=True):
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
    return text.plain(f"{section.component} {number}: {meetings or 'no set time'}")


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


# --- Weekly calendar ---------------------------------------------------------------------------


def _week(options: list[Schedule]) -> None:
    labels = [s.label for s in options]
    seed("calendar", labels, {"calendar-schedule": labels[0]})
    st.subheader("Week")
    chosen = st.segmented_control("Show schedule", labels, key="calendar-schedule")
    schedule = next((s for s in options if s.label == chosen), options[0])
    blocks = week_blocks(schedule)
    if blocks:
        dark = st.context.theme.type == "dark"
        st.vega_lite_chart(
            blocks,
            week_chart(schedule, blocks, dark=dark),
            theme=None,
            width="stretch",
            key="calendar-week",
            alt=f"Weekly calendar of schedule {schedule.label}. Its card lists the same times.",
        )
    if unscheduled := [s for s in schedule.sections if not s.meetings]:
        st.caption(f"No set time: {text.plain(', '.join(s.section_id for s in unscheduled))}")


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


def week_chart(schedule: Schedule, blocks: list[dict[str, Any]], *, dark: bool) -> dict[str, Any]:
    ink, faint = ("#efefef", "#9c9c9c") if dark else ("#191919", "#666666")
    palette = DARK if dark else LIGHT
    courses = schedule.course_ids
    colors = [palette[i] if i < len(palette) else OTHER for i in range(len(courses))]
    days = [d for d in DAYS if d not in ("Sat", "Sun") or any(b["day"] == d for b in blocks)]
    first = min(8, int(min(b["start"] for b in blocks)))
    last = max(17, -int(-max(b["end"] for b in blocks) // 1))
    y = {
        "field": "start",
        "type": "quantitative",
        "title": None,
        "scale": {"domain": [last, first], "nice": False, "zero": False},
        "axis": {
            "values": list(range(first, last + 1)),
            "labelExpr": "(datum.value % 12 || 12) + (datum.value < 12 ? ' AM' : ' PM')",
            "labelColor": faint,
            "gridColor": faint,
            "gridOpacity": 0.25,
            "domain": False,
            "ticks": False,
        },
    }
    x = {
        "field": "day",
        "type": "nominal",
        "sort": days,
        "title": None,
        "scale": {"domain": days, "paddingInner": 0.06},
        "axis": {
            "orient": "top", "labelAngle": 0, "labelColor": ink, "labelFontSize": 13,
            "domain": False, "ticks": False,
        },
    }  # fmt: skip
    color = {
        "field": "course",
        "type": "nominal",
        "scale": {"domain": courses, "range": colors},
        "legend": None,  # every block names its course
    }
    words = {"align": "left", "baseline": "top", "color": ink, "dx": 9, "clip": True}
    edge = {**x, "bandPosition": 0}
    return {
        "height": (last - first) * HOUR_HEIGHT,
        "background": None,
        "view": {"stroke": None},
        "encoding": {
            "y": y,
            "tooltip": [
                {"field": "section", "title": "Section"},
                {"field": "kind", "title": "Type"},
                {"field": "time", "title": "Time"},
            ],
        },
        "layer": [
            {
                "mark": {"type": "bar", "fillOpacity": 0.22, "cornerRadius": 4},
                "encoding": {"x": x, "y2": {"field": "end"}, "color": color},
            },
            {
                "mark": {"type": "rule", "strokeWidth": 4},
                "encoding": {"x": edge, "y2": {"field": "end"}, "color": color},
            },
            {
                "mark": {"type": "text", "fontWeight": "bold", "fontSize": 12, "dy": 5, **words},
                "encoding": {"x": edge, "text": {"field": "course"}},
            },
            {
                "mark": {"type": "text", "fontSize": 11, "dy": 20, **words},
                "encoding": {"x": edge, "text": {"field": "kind"}},
            },
        ],
    }
