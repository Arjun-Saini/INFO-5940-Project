"""The week ahead: kinds, the heavy-week alert and the order to work in."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from app import service
from app.models.events import CandidateEvent, EventStatus
from app.state import save_state
from app.tools.workload import NEW_YORK, assess, kind_of
from tests.fakes import session
from tests.fakes.session import SESSION

MONDAY = date(2026, 10, 12)


def event(name, due, n=1, status=EventStatus.CONFIRMED, course="CS 4780"):
    return CandidateEvent(
        event_id=f"doc-e{n}", document_id="doc", course_id=course, assignment=name,
        original_wording=name, interpreted=due, source_chunk_id="c", status=status,
    )  # fmt: skip


@pytest.mark.parametrize(
    "name, kind",
    [
        ("Prelim 1", "exam"), ("Midterm", "exam"), ("Final exam", "exam"), ("Final", "exam"),
        ("Final project", "project"), ("Project milestone 2", "project"), ("HW3", "homework"),
        ("Homework 4", "homework"), ("Problem set 2", "homework"), ("Quiz 3", "quiz"),
        ("In-class notebook", "other"),
    ],
)  # fmt: skip
def test_kinds_come_from_the_name(name, kind):
    assert kind_of(name) == kind


def test_only_the_next_seven_days_count_and_undated_ones_are_counted_apart():
    events = [
        event("HW3", date(2026, 10, 14), 1),
        event("HW4", date(2026, 10, 19), 2),  # eight days on
        event("HW2", date(2026, 10, 11), 3),  # yesterday
        event("Final project", None, 4, EventStatus.TBD),
    ]
    week = assess(events, MONDAY)
    assert [i.assignment for i in week.items] == ["HW3"] and week.undated == 1
    assert week.level == "light" and week.end == date(2026, 10, 18)


def test_two_exams_make_a_heavy_week_and_an_exam_is_started_before_an_earlier_homework():
    events = [
        event("HW3", date(2026, 10, 15), 1),
        event("Prelim 1", datetime(2026, 10, 16, 19, 30, tzinfo=NEW_YORK), 2),
        event("Midterm", date(2026, 10, 17), 3, course="CS 4740"),
    ]
    week = assess(events, MONDAY)
    assert week.level == "heavy" and [i.assignment for i in week.exams] == ["Prelim 1", "Midterm"]
    assert [i.assignment for i in week.items] == ["Prelim 1", "Midterm", "HW3"]
    assert week.items[0].start_by == MONDAY and week.items[2].start_by == date(2026, 10, 13)
    assert week.items[0].due_text == "Fri, Oct 16, 7:30 PM"


def test_one_exam_is_an_exam_week_but_not_heavy():
    week = assess([event("Prelim 1", date(2026, 10, 15))], MONDAY)
    assert week.level == "normal" and week.exams


def test_many_homeworks_are_heavy_and_unconfirmed_dates_are_counted():
    events = [
        event(f"HW{n}", date(2026, 10, 13 + n % 5), n, EventStatus.AWAITING_REVIEW)
        for n in range(6)
    ]
    week = assess(events, MONDAY)
    assert week.level == "heavy" and week.unconfirmed == 6


def test_the_service_reads_only_the_kept_courses(events):
    save_state(session.kept())
    events.add(event("Prelim 1", date(2026, 10, 15), 1, course="CS 4780"))
    events.add(event("Prelim 1", date(2026, 10, 15), 2, course="CS 9999"))
    week = service.week_ahead(SESSION, today=MONDAY)
    assert [i.course_id for i in week.items] == ["CS 4780"]
