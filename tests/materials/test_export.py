"""export_ics (T-7): BR-39 to 43, US-15, NFR-TEST-05(e)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from icalendar import Calendar

from app.models.events import EventStatus, NothingToExport
from app.tools import export
from tests import strategies as own
from tests.fakes import materials as fake
from tests.fakes.session import SESSION

NEW_YORK = export.NEW_YORK


def entries(file):
    return Calendar.from_ical(file.content).walk("VEVENT")


def event(number=1, **fields):
    from app.models.events import CandidateEvent

    given = {
        "event_id": f"doc-1-e{number}", "document_id": "doc-1", "course_id": fake.COURSE,
        "assignment": "HW3", "original_wording": "due Friday of Week 6 at 11:59 PM",
        "interpreted": datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK),
        "source_chunk_id": "doc-1-p5-1", "status": EventStatus.CONFIRMED,
    }  # fmt: skip
    return CandidateEvent(**(given | fields))


def build(store, events, *rows, courses=(fake.COURSE,)):
    store.add("the source")
    events.add(*rows)
    return export.build(SESSION, list(courses))


def test_a_timed_and_an_all_day_deadline(store, events):  # US-15
    prelim = event(
        2, assignment="Prelim 1", interpreted=date(2026, 10, 15), all_day=True,
        original_wording="Thursday of Week 8, in class",
    )  # fmt: skip
    file = build(store, events, event(), prelim)
    assert (file.filename, file.event_count) == ("coursepilot-deadlines.ics", 2)
    hw3, all_day = entries(file)
    assert hw3["SUMMARY"] == f"{fake.COURSE}: HW3" and hw3["UID"] == "doc-1-e1@coursepilot"
    assert hw3["DTSTART"].params["TZID"] == "America/New_York" and "DTEND" not in hw3
    assert hw3.decoded("DTSTART") == datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK)
    assert hw3["DESCRIPTION"] == (
        'Due: "due Friday of Week 6 at 11:59 PM"\nSource: cs3780-syllabus.pdf, Schedule, p. 5'
    )
    assert all_day.decoded("DTSTART") == date(2026, 10, 15)
    assert all_day.decoded("DTEND") == date(2026, 10, 16)
    text = file.content.decode()
    assert text.count("BEGIN:VTIMEZONE") == 1 and "DTSTART;VALUE=DATE:20261015" in text
    assert "PRODID:-//CoursePilot//EN" in text and "VERSION:2.0" in text


def test_only_confirmed_deadlines_of_current_courses(store, events):  # US-15
    others = [
        event(n, status=status, interpreted=None if status is EventStatus.TBD else date(2026, 9, 1))
        for n, status in enumerate(EventStatus, 2)
        if status is not EventStatus.CONFIRMED
    ]
    events.add(event(9, event_id="doc-9-e1"), session="other-session")
    file = build(store, events, event(), event(8, course_id="CS 2110"), *others)
    assert [e["UID"] for e in entries(file)] == ["doc-1-e1@coursepilot"]


def test_nothing_confirmed(store, events):  # US-15
    assert isinstance(
        build(store, events, event(status=EventStatus.AWAITING_REVIEW)), NothingToExport
    )


def test_a_source_without_a_heading():
    chunk = fake.chunk("x", heading=None, pages="2-3")
    assert export.source_line(chunk) == "cs3780-syllabus.pdf, p. 2-3"


def _icalendar_keeps(event):
    """The library turns these two characters, in any text, into a line break."""
    return "\\N" not in event.assignment + event.original_wording


@given(st.lists(own.events().filter(_icalendar_keeps), max_size=8, unique_by=lambda e: e.event_id))
def test_the_file_holds_exactly_the_confirmed_deadlines(drawn):  # NFR-TEST-05(e)
    drawn = [e.model_copy(update={"course_id": fake.COURSE}) for e in drawn]
    documents = fake.Documents()
    events = fake.Events(documents)
    with pytest.MonkeyPatch.context() as patch:
        documents.install(patch)
        events.install(patch)
        source = fake.chunk("x")
        documents.insert(SESSION, fake.document(), [source], [fake.vector("x")])
        events.add(*(e.model_copy(update={"source_chunk_id": source.chunk_id}) for e in drawn))
        file = export.build(SESSION, [fake.COURSE])

    confirmed = {f"{e.event_id}@coursepilot": e for e in drawn if e.status == "confirmed"}
    if not confirmed:
        assert isinstance(file, NothingToExport)
        return
    assert file.event_count == len(confirmed)
    read = {str(e["UID"]): e for e in entries(file)}
    assert read.keys() == confirmed.keys()
    for uid, event in confirmed.items():
        start = read[uid].decoded("DTSTART")
        assert start == event.interpreted
        assert isinstance(start, datetime) is not event.all_day
        if event.all_day:
            assert read[uid].decoded("DTEND") - start == timedelta(days=1)
        else:
            assert start.utcoffset() == event.interpreted.utcoffset()
        assert str(read[uid]["SUMMARY"]) == f"{event.course_id}: {event.assignment}"
        assert str(read[uid]["DESCRIPTION"]) == (
            f'Due: "{event.original_wording}"\nSource: cs3780-syllabus.pdf, Schedule, p. 5'
        )
