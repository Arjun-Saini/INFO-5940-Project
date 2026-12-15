"""Dates in course documents (DT-1): BR-18, 23, 24, 31, 32."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.models.derived import TermInfo
from app.tools import dates
from app.tools.dates import NEW_YORK, Anchor
from tests import strategies as own

DERIVED = Anchor(date(2026, 8, 26), "derived")  # FA26, a Wednesday


def read(wording, anchor=DERIVED):
    return dates.resolve(dates.parse_wording(wording), anchor, 2026)


@pytest.mark.parametrize(
    "wording, expected",
    [
        ("due Friday of Week 6 at 11:59 PM", datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK)),
        ("Thursday of Week 8, in class", date(2026, 10, 15)),
        ("Week 6, Friday, 11:59pm", datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK)),
        ("Fri. Week 6", date(2026, 10, 2)),
        ("December 5", date(2026, 12, 5)),
        ("Sept. 9 at 5 p.m.", datetime(2026, 9, 9, 17, 0, tzinfo=NEW_YORK)),
        ("Tue 10/13, 7:30-9:00 PM", datetime(2026, 10, 13, 19, 30, tzinfo=NEW_YORK)),
        ("10/13, 11:00 - 1:00 pm", datetime(2026, 10, 13, 11, 0, tzinfo=NEW_YORK)),
        ("Dec 5, 2025", date(2025, 12, 5)),  # the year that is written wins
        ("10/13/26 23:59", datetime(2026, 10, 13, 23, 59, tzinfo=NEW_YORK)),
    ],
)
def test_wording_that_gives_a_date(wording, expected):
    result = read(wording)
    assert result.value == expected
    assert result.all_day is not isinstance(expected, datetime)


@pytest.mark.parametrize(
    "wording",
    [
        "TBD", "to be announced", "Week 8", "Friday", "Friday of Week 0", "Friday of Week 25",
        "February 30", "13/45", "Oct 5 or Oct 12", "Friday of Week 6 or Monday of Week 7", "",
        "in class",
    ],
)  # fmt: skip
def test_wording_that_gives_no_date(wording):
    assert read(wording).value is None


@pytest.mark.parametrize("wording", ["Oct 13 at 7:30", "Oct 13, in class", "Oct 13, 10 AM or 2 PM"])
def test_an_unclear_time_is_left_out(wording):  # DEC-09: no time is invented
    assert read(wording).value == date(2026, 10, 13)


def test_only_dates_from_a_week_number_have_an_anchor():
    assert read("Friday of Week 6").anchor_source == "derived"
    assert read("October 2").anchor_source is None
    assert read("Friday of Week 6", anchor=None).value is None


def test_an_override_moves_the_weeks():  # US-14
    moved = read("Friday of Week 6 at 11:59 PM", Anchor(date(2026, 8, 31), "override"))
    assert moved.value == datetime(2026, 10, 9, 23, 59, tzinfo=NEW_YORK)
    assert moved.anchor_source == "override"


def test_anchor_precedence():  # DEC-06
    override = date(2026, 8, 31)
    derived = TermInfo(term="FA26", anchor=date(2026, 8, 26), anchor_source="derived")
    term_start = TermInfo(term="FA26", anchor=date(2026, 8, 24), anchor_source="override")
    assert dates.choose_anchor(override, term_start) == Anchor(override, "override")
    assert dates.choose_anchor(None, term_start) == Anchor(date(2026, 8, 24), "term_start")
    assert dates.choose_anchor(None, derived) == DERIVED
    assert dates.choose_anchor(None, None) is None


def test_describe():
    due = datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK)
    assert dates.describe(due) == "Friday, October 2, 2026, 11:59 PM ET"
    assert dates.describe(date(2026, 10, 15)) == "Thursday, October 15, 2026"


def test_daylight_saving_time_is_followed():
    summer, winter = read("October 30 at 5 PM").value, read("November 3 at 5 PM").value
    assert (summer.utcoffset(), winter.utcoffset()) == (timedelta(hours=-4), timedelta(hours=-5))


weeks, weekdays = st.integers(1, dates.MAX_WEEK), st.integers(0, 6)


@given(own.anchors, weeks, weekdays)
def test_a_day_of_week_n_is_in_week_n(anchor, week, weekday):  # PBT-03
    day = dates.day_of_week_n(anchor, week, weekday)
    monday = day - timedelta(days=day.weekday())
    anchor_monday = anchor - timedelta(days=anchor.weekday())
    assert day.weekday() == weekday
    assert (monday - anchor_monday).days == 7 * (week - 1)


@given(own.anchors, weeks, weekdays, st.integers(0, 6))
def test_only_the_anchors_week_matters(anchor, week, weekday, other):  # PBT-03
    day = dates.day_of_week_n(anchor, week, weekday)
    same_week = anchor - timedelta(days=anchor.weekday()) + timedelta(days=other)
    assert dates.day_of_week_n(same_week, week, weekday) == day
    next_week = anchor + timedelta(days=7)
    assert dates.day_of_week_n(next_week, week, weekday) == day + timedelta(days=7)


@given(own.written_days, own.written_times)
def test_every_written_form_reads_back_the_same(written_day, written_time):  # PBT-02
    (day, day_text), (at, time_text) = written_day, written_time
    parsed = dates.parse_wording(f"due {day_text} at {time_text}")
    assert (parsed.kind, parsed.month, parsed.day, parsed.at) == (
        "absolute", day.month, day.day, at,
    )  # fmt: skip


@given(own.anchors, weeks, weekdays, st.none() | own.clock_times)
def test_a_description_reads_back_as_the_same_date(anchor, week, weekday, at):  # PBT-02
    day = dates.day_of_week_n(anchor, week, weekday)
    value = day if at is None else datetime.combine(day, at, tzinfo=NEW_YORK)
    assert dates.resolve(dates.parse_wording(dates.describe(value)), None, 1999).value == value


def test_midnight_and_noon():
    assert [c.at for c in dates.find_times("12:00 AM and 12 pm")] == [time(0), time(12)]
