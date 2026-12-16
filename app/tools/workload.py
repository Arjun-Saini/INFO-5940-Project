"""How heavy the next seven days are, and an order to work in (deterministic, no model).

Each deadline gets a kind from its name, a weight, and a lead time: an exam needs days of review
and a project days of work, while a homework can be started two days ahead. Work is ordered by
when it should be started, so a Friday prelim can come before a Wednesday homework.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.db import events_repo
from app.models.events import CandidateEvent, EventStatus
from app.models.workload import Kind, Level, WeekItem, WeekLoad

NEW_YORK = ZoneInfo("America/New_York")
DAYS = 7
# Checked in this order, so "final project" is a project and "final exam" an exam.
KINDS: tuple[tuple[Kind, re.Pattern[str]], ...] = (
    ("project", re.compile(r"\b(project|milestone|proposal|report|paper|essay|presentation)\b")),
    ("exam", re.compile(r"\b(prelim|midterm|mid-term|final|finals|exam|examination|test)\b")),
    ("quiz", re.compile(r"\bquiz(zes)?\b")),
    ("homework", re.compile(r"\b(hw|homework|assignment|a\d+|p\d+|problem set|pset|ps\d*|lab)\b")),
)  # fmt: skip
WEIGHT: dict[Kind, int] = {"exam": 3, "project": 3, "homework": 1, "quiz": 1, "other": 1}
LEAD_DAYS: dict[Kind, int] = {"exam": 4, "project": 5, "homework": 2, "quiz": 1, "other": 1}
HEAVY_WEIGHT = 6  # e.g. two exams, or an exam and three homeworks
NORMAL_WEIGHT = 3


def kind_of(assignment: str) -> Kind:
    name = re.sub(r"(\D)(\d)", r"\1 \2", assignment.lower())  # "hw3" -> "hw 3"
    name = re.sub(r"\bhw (\d)", r"hw \1", name)
    for kind, pattern in KINDS:
        if pattern.search(name) or pattern.search(assignment.lower()):
            return kind
    return "other"


def due_date(event: CandidateEvent) -> date | None:
    value = event.interpreted
    if isinstance(value, datetime):
        return value.astimezone(NEW_YORK).date()
    return value


def _due_text(event: CandidateEvent) -> str:
    value = event.interpreted
    if isinstance(value, datetime):
        local = value.astimezone(NEW_YORK)
        clock = f"{local.hour % 12 or 12}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
        return f"{local:%a, %b} {local.day}, {clock}"
    assert value is not None
    return f"{value:%a, %b} {value.day}, all day"


def assess(events: Sequence[CandidateEvent], today: date) -> WeekLoad:
    """The deadlines due from today through the next six days."""
    end = today + timedelta(days=DAYS - 1)
    items = []
    undated = 0
    for event in events:
        due = due_date(event)
        if due is None:
            undated += 1
            continue
        if not today <= due <= end:
            continue
        kind = kind_of(event.assignment)
        items.append(
            WeekItem(
                event_id=event.event_id,
                course_id=event.course_id,
                assignment=event.assignment,
                kind=kind,
                due=due,
                due_text=_due_text(event),
                start_by=max(today, due - timedelta(days=LEAD_DAYS[kind])),
                confirmed=event.status is EventStatus.CONFIRMED,
            )
        )
    items.sort(key=lambda i: (i.start_by, -WEIGHT[i.kind], i.due, i.course_id, i.assignment))
    weight = sum(WEIGHT[i.kind] for i in items)
    exams = [i for i in items if i.kind == "exam"]
    return WeekLoad(
        level=_level(weight, exams, items),
        start=today,
        end=end,
        items=items,
        exams=exams,
        weight=weight,
        undated=undated,
        unconfirmed=sum(not i.confirmed for i in items),
    )


def _level(weight: int, exams: list[WeekItem], items: list[WeekItem]) -> Level:
    if not items:
        return "none"
    big = sum(i.kind in ("exam", "project") for i in items)
    if weight >= HEAVY_WEIGHT or len(exams) >= 2 or big >= 2:
        return "heavy"
    return "normal" if weight >= NORMAL_WEIGHT or exams else "light"


def today() -> date:
    return datetime.now(NEW_YORK).date()


def week_for(session_id: str, course_ids: Sequence[str], on: date | None = None) -> WeekLoad:
    """The week ahead for these courses' deadlines, as stored for this session."""
    return assess(events_repo.for_courses(session_id, course_ids), on or today())
