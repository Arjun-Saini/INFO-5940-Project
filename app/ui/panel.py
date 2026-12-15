"""The interpretation panel: what CoursePilot understood, for the student to correct (US-02)."""

from __future__ import annotations

from datetime import time
from typing import Any

import streamlit as st
from pydantic import ValidationError

from app import service
from app.models.chat import ChatResponse
from app.models.courses import DAYS, format_time
from app.models.planning import (
    CreditRange,
    HardConstraints,
    Interpretation,
    PlanResponse,
    SoftPreferences,
    TopicCourse,
    TopicSet,
)
from app.ui import text
from app.ui.session import Store, seed, show_notice

NO_NEW_SCHEDULES = "Nothing fits your new limits. These schedules are from before."
TIMES = [time(hour, minute) for hour in range(7, 23) for minute in (0, 30)]


def show(page: Store) -> None:
    show_notice(page, "plan")
    plan = page.snapshot.interpretation
    if plan is None:
        return
    seed("panel", plan.model_dump_json(), _values(plan))
    settled = bool(page.snapshot.candidates) and not page.outdated
    is_open = page.focus == "plan" and not settled
    with (
        # Streamlit keeps an expander as the student left it, unless its key changes.
        st.expander(
            "**How I read your request**",
            expanded=is_open,
            key=f"panel-{is_open}-{len(page.history)}",
        ),
        st.form("panel-form", border=False, enter_to_submit=False),
    ):
        for topic in plan.unmatched_topics:
            st.warning(
                f"No topic matches {text.plain(topic)}. Choose courses under Include, or describe "
                "the topic another way in the chat."
            )
        must, nice = st.columns([2, 1], gap="large")
        with must:
            st.markdown("**Must have** (hard limits)")
            _hard(page, plan)
        with nice:
            st.markdown("**Nice to have** (preferences)")
            _soft(plan)
        for index, topic_set in enumerate(plan.topic_sets):
            _topic(topic_set, index)
        st.caption("Changes here take effect when you choose Find schedules.")
        submitted = st.form_submit_button("Find schedules", type="primary", key="panel-find")
    if submitted:
        with st.spinner("Finding schedules..."):
            _find(page, plan)
        st.rerun()


def _values(plan: Interpretation) -> dict[str, Any]:
    """What each field starts with."""
    values: dict[str, Any] = {
        "panel-no-days": plan.hard.no_days,
        "panel-earliest": plan.hard.earliest_start,
        "panel-latest": plan.hard.latest_end,
        "panel-credits-min": float(plan.credit_range.min),
        "panel-credits-max": float(plan.credit_range.max),
        "panel-include": plan.inclusions,
        "panel-exclude": plan.exclusions,
        "panel-free-days": plan.soft.free_days,
        "panel-target": plan.soft.credit_target,
        "panel-lighter": plan.soft.low_workload,
    }
    for index, topic in enumerate(plan.topic_sets):
        values[f"panel-topic-{index}-count"] = topic.count
        for course in topic.courses:
            values[f"panel-topic-{index}-{course.course_id}"] = course.selected
    return values


def _hard(page: Store, plan: Interpretation) -> None:
    days, earliest, latest = st.columns([2, 1, 1])
    days.multiselect(
        "No classes on", DAYS, key="panel-no-days", placeholder="Any day is fine", select_all=False
    )
    _time(earliest, "Nothing before", "panel-earliest", plan.hard.earliest_start)
    _time(latest, "Nothing after", "panel-latest", plan.hard.latest_end)

    low, high, label = st.columns([1, 1, 2], vertical_alignment="bottom")
    low.number_input("Credits, at least", 1.0, 30.0, step=1.0, format="%g", key="panel-credits-min")
    high.number_input("Credits, at most", 1.0, 30.0, step=1.0, format="%g", key="panel-credits-max")
    if plan.credit_range.is_default:
        label.badge("Default range, because you didn't give one", color="gray")

    titles = {c.course_id: c.title for c in page.catalog.courses if c.title}
    offered = list(dict.fromkeys([*titles, *plan.inclusions, *plan.exclusions]))
    include, exclude = st.columns(2)
    for column, name, key in (
        (include, "Include", "panel-include"),
        (exclude, "Leave out", "panel-exclude"),
    ):
        column.multiselect(
            name,
            offered,
            key=key,
            format_func=lambda c: f"{c} {titles.get(c, '')}".strip(),
            placeholder="Search by code or title",
            select_all=False,
        )


def _time(column: Any, label: str, key: str, current: time | None) -> None:
    options = sorted({*TIMES, *([current] if current else [])})
    column.selectbox(
        label,
        options,
        index=None,
        key=key,
        format_func=format_time,
        placeholder="No limit",
    )


def _soft(plan: Interpretation) -> None:
    st.multiselect(
        "Keep free if possible", DAYS, key="panel-free-days", placeholder="No preference"
    )
    st.number_input(
        "Aim for this many credits",
        1.0,
        30.0,
        value=None,
        step=1.0,
        format="%g",
        key="panel-target",
        placeholder="No preference",
    )
    if plan.soft.low_workload:
        st.checkbox("Lighter workload", key="panel-lighter")


def _topic(topic: TopicSet, index: int) -> None:
    st.markdown(f"**{_topic_name(topic.tag)} courses** (hard limit)")
    st.number_input(
        "How many to take from the checked courses (0 removes this limit)",
        0,
        6,
        key=f"panel-topic-{index}-count",
        width=420,
    )
    columns = st.columns(2)
    for position, course in enumerate(topic.courses):
        with columns[position % 2]:
            st.checkbox(
                _course_label(course),
                key=f"panel-topic-{index}-{course.course_id}",
                help=f"**{text.plain(course.title)}**: "
                + text.plain(course.justification or "No explanation was recorded."),
            )


def _course_label(course: TopicCourse) -> str:
    """The title comes last, because Streamlit cuts off what does not fit on one line."""
    match = f"{course.confidence:.0%} match"
    if course.uncertain:
        match = f"**uncertain**, {match}"
    return f"{course.course_id} ({match}) {text.plain(course.title)}"


def _topic_name(tag: str) -> str:
    return text.plain(tag.upper() if len(tag) <= 3 else tag.replace("_", " ").capitalize())


def _edited(plan: Interpretation) -> Interpretation:
    """The plan with the student's edits. Raises ValidationError if they contradict each other."""
    field = st.session_state
    low, high = field["panel-credits-min"], field["panel-credits-max"]
    unchanged = (low, high) == (plan.credit_range.min, plan.credit_range.max)
    topics = [
        TopicSet(
            tag=topic.tag,
            count=count,
            courses=[
                c.model_copy(update={"selected": field[f"panel-topic-{index}-{c.course_id}"]})
                for c in topic.courses
            ],
        )
        for index, topic in enumerate(plan.topic_sets)
        if (count := field[f"panel-topic-{index}-count"])
    ]
    return plan.model_copy(
        update={
            "hard": HardConstraints(
                no_days=field["panel-no-days"],
                earliest_start=field["panel-earliest"],
                latest_end=field["panel-latest"],
                required_categories=plan.hard.required_categories,
            ),
            "soft": SoftPreferences(
                free_days=field["panel-free-days"],
                credit_target=field["panel-target"],
                low_workload=field.get("panel-lighter", False),
            ),
            "credit_range": CreditRange(
                min=low, max=high, is_default=plan.credit_range.is_default and unchanged
            ),
            "topic_sets": topics,
            "inclusions": field["panel-include"],
            "exclusions": field["panel-exclude"],
        }
    )


def _find(page: Store, plan: Interpretation) -> None:
    try:
        edited = _edited(plan)
    except ValidationError:
        page.notices["plan"] = ("error", "The minimum credits must not exceed the maximum.")
        return
    solved(page, page.attempt("plan", lambda: service.solve_confirmed(page.session_id, edited)))


def solved(page: Store, response: PlanResponse | None) -> None:
    """Show the result of Find schedules, pin or exclude."""
    if response is None:
        return
    page.history.append(
        ChatResponse(trace_id=response.trace_id, intent="plan_schedule", reply=response.reply)
    )
    page.snapshot = None
    page.details.clear()
    page.focus = "plan"
    page.outdated = None if response.result.schedules else NO_NEW_SCHEDULES
