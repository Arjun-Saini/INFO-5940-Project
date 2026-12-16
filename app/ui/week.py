"""Your next seven days: how heavy they are, an alert for a heavy or exam week, and an order to
work in. The judgment is made by app.tools.workload; this only shows it."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from app import service
from app.models.workload import WeekItem, WeekLoad
from app.ui import text
from app.ui.session import Store

ACTION = {
    "exam": "start reviewing for",
    "project": "work on",
    "homework": "start",
    "quiz": "review for",
    "other": "do",
}
TIPS = (
    "Give exams and projects time first: they can't be done in one night, and homework can "
    "fill the gaps between study sessions.",
    "If two deadlines fall on the same day, ask about an extension or use a slip day early, "
    "not the night before.",
)
SHOWN = "week-alert-shown"


def load(page: Store) -> WeekLoad | None:
    if page.snapshot.active_schedule is None:
        return None
    if page.week is None:
        try:
            page.week = service.week_ahead(page.session_id)
        except service.UserFacingError:
            return None
    return page.week


def alert(page: Store) -> None:
    """Once per visit: a toast if the week ahead is heavy or has an exam."""
    week = load(page)
    if week is None or st.session_state.get(SHOWN) or week.level == "none":
        return
    if week.level == "heavy":
        st.toast(f"Heavy week ahead: {_count(week)} in the next 7 days.", icon=":material/warning:")
    elif week.exams:
        st.toast(f"Exam this week: {_names(week.exams)}.", icon=":material/school:")
    else:
        return
    st.session_state[SHOWN] = True


def show(page: Store) -> None:
    week = load(page)
    if week is None or (week.level == "none" and not week.undated):
        return
    heavy = week.level == "heavy"
    with st.container(key=f"card-week-{week.level}"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f"#### {_title(week)}", width="content")
            if heavy:
                st.badge("Heavy week", color="red", icon=":material/warning:")
            elif week.exams:
                st.badge("Exam week", color="orange", icon=":material/school:")
            st.caption(f"{_day(week.start)} to {_day(week.end)}")
        if not week.items:
            st.caption("Nothing is due in the next 7 days.")
        else:
            st.markdown(_summary(week))
            st.markdown("**Suggested order**" if heavy or week.exams else "**Coming up**")
            st.markdown("\n".join(_line(n, i, week.start) for n, i in enumerate(week.items, 1)))
            if heavy:
                st.caption("  \n".join(f"Tip: {tip}" for tip in TIPS))
        notes = []
        if week.unconfirmed:
            verb = "isn't" if week.unconfirmed == 1 else "aren't"
            notes.append(
                f"{week.unconfirmed} of these dates {verb} confirmed yet. Check them in Deadlines."
            )
        if week.undated:
            plural = "s have" if week.undated > 1 else " has"
            notes.append(f"{week.undated} deadline{plural} no date yet, so it isn't counted here.")
        if notes:
            st.caption("  \n".join(notes))


def _title(week: WeekLoad) -> str:
    if week.level == "heavy":
        return "Heavy week ahead"
    if week.exams:
        return "Exam this week"
    return "Your next 7 days"


def _summary(week: WeekLoad) -> str:
    words = f"**{_count(week)}** in the next 7 days"
    if week.exams:
        words += f", including **{text.plain(_names(week.exams))}**"
    if week.level == "heavy":
        words += ". That's a lot at once, so here's an order that leaves time for each."
    return words + ("" if words.endswith(".") else ".")


def _line(number: int, item: WeekItem, today: date) -> str:
    when = _start(item.start_by, today)
    what = f"{text.plain(item.course_id)} {text.plain(item.assignment)}"
    unsure = " (date not confirmed)" if not item.confirmed else ""
    return (
        f"{number}. **{when}:** {ACTION[item.kind]} {what}, due {text.plain(item.due_text)}{unsure}"
    )


def _start(day: date, today: date) -> str:
    if day <= today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    return f"{day:%A}"


def _count(week: WeekLoad) -> str:
    n = len(week.items)
    return f"{n} deadline{'s' if n != 1 else ''}"


def _names(items: list[WeekItem]) -> str:
    return ", ".join(f"{i.assignment} ({i.course_id}) on {i.due:%a}" for i in items)


def _day(value: date) -> str:
    return f"{value:%a, %b} {value.day}"
