"""Citation validation (CV-1): BR-17, BR-18, US-12."""

from __future__ import annotations

from datetime import timedelta

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from app.models.materials import DraftAnswer, Passage
from app.tools.citations import NO_CITATION, find_facts, sentences, validate
from tests import strategies as own
from tests.fakes import materials as fake

LATE = (
    "Homework may be submitted up to 48 hours late with a 10% penalty per day. "
    "You have 5 slip days for the semester."
)
SCHEDULE = "HW3 (kernels): due Friday of Week 6 at 11:59 PM\nPrelim 1: Thursday of Week 8, in class"


def evidence(*texts):
    return [Passage(label=f"C{n}", chunk=fake.chunk(text, n)) for n, text in enumerate(texts, 1)]


def check(text, *passages):
    import re

    cited = list(dict.fromkeys(re.findall(r"\[(C\d+)\]", text)))
    return validate(DraftAnswer(text=text, cited=cited), evidence(*(passages or (LATE, SCHEDULE))))


@pytest.mark.parametrize(
    "answer",
    [
        "You can hand it in up to 48 hours late, with a 10% penalty per day [C1].",
        "There is a ten percent penalty per day, and you have five slip days. [C1]",
        "You have 5 slip days [C1]. HW3 is due Friday of Week 6 at 11:59 p.m. [C2].",
        "HW3 is due on Friday, Week 6, at 23:59 [C2]. Homework 3 covers kernels [C2].",
        "Prelim 1 for CS 3780 is on Thursday of Week 8, in class [C2].",
        "Late homework:\n- up to 48 hours [C1]\n- 10 percent per day [C1]",
        "1. Homework may be 48 hours late [C1]\n2. There are 5 slip days [C1]",
        "Late work is penalized [C1]. No one is exempt.",
        "I couldn't find the room for the prelim in your materials.",
        "The syllabus doesn’t mention a room for Prelim 1.",
    ],
)
def test_supported_answers(answer):
    assert check(answer).problems == []


@pytest.mark.parametrize(
    "answer, problem",
    [
        ("Up to 48 hours late [C7].", "[C7] is not one of the passages"),
        ("Up to 72 hours late [C1].", '"72"'),
        ("There is a 20% penalty [C1].", '"20%"'),
        ("There is a 5% penalty [C1].", '"5%"'),  # 5 is there, but as slip days
        ("Up to 48 hours late.", NO_CITATION),
        ("Late work is accepted.", NO_CITATION),
        ("You have 5 slip days [C1]. The penalty is 10%.", "The penalty is 10%."),
        ("You have 5 slip days [C2].", '"5"'),  # another passage says it
        ("HW3 is due Friday of Week 7 [C2].", "Week 7"),
        ("HW3 is due Monday of Week 6 [C2].", "Monday of Week 6"),
        ("HW3 is due at 11:59 AM [C2].", "11:59 AM"),
        ("HW3 is due October 2 [C2].", "October 2"),  # a computed date (DEC-24)
        ("HW3 is due 10/2 [C2].", "10/2"),
        ("I couldn't find the room, but the prelim has 12 questions.", "12 questions"),
    ],
)
def test_unsupported_answers(answer, problem):
    result = check(answer)
    assert not result.valid
    assert any(problem in p for p in result.problems)


def test_a_fact_may_come_from_any_passage_cited_in_its_sentence():
    assert check("48 hours late at most, and HW3 is in Week 6 [C1][C2].").valid


def test_a_written_year_must_agree():
    assert check("It is on December 9, 2026 [C1].", "Final: Dec 9").valid
    assert check("It is on Dec. 9 [C1].", "Final: December 9, 2026").valid
    assert not check("It is on December 9, 2027 [C1].", "Final: December 9, 2026").valid


def test_sentences_keep_their_citations():
    assert sentences("Due at 5 p.m. on Friday. [C1] See Prelim 1. [C2][C3]") == [
        "Due at 5 PM on Friday [C1].",
        "See Prelim 1 [C2][C3].",
    ]


# --- Properties (PBT-03)


@given(own.calendar_days, st.data())
def test_every_way_to_write_a_date_is_the_same_date(day, data):
    written = data.draw(st.sampled_from(own.day_styles(day)))
    other = data.draw(st.sampled_from(own.day_styles(day)))
    assert check(f"It is due {written} [C1].", f"Due {other}").valid, (written, other)


@given(own.calendar_days, st.integers(1, 27), st.data())
def test_another_date_never_passes(day, shift, data):
    other = day + timedelta(days=shift)
    assume((other.month, other.day) != (day.month, day.day))
    written = data.draw(st.sampled_from(own.day_styles(other)))
    assert not check(f"It is due {written} [C1].", f"Due {day:%B} {day.day}").valid


@given(own.clock_times, st.data())
def test_every_way_to_write_a_time_is_the_same_time(at, data):
    first, second = (
        data.draw(st.sampled_from(own.clock_styles(at))),
        data.draw(st.sampled_from(own.clock_styles(at))),
    )
    assert check(f"It closes at {first} [C1].", f"Closes at {second}").valid, (first, second)


@given(st.integers(1, 10), st.integers(0, 100))
def test_a_percentage_only_matches_itself(a, b):
    words = "one two three four five six seven eight nine ten".split()
    for written in (f"{a}%", f"{a} percent", f"{words[a - 1]} percent"):
        assert check(f"You lose {written} [C1].", f"The penalty is {b}%").valid is (a == b)


def test_names_and_codes_are_not_facts():
    assert not find_facts("CS 3780 Homework 3, HW3, Prelim 1 and Problem Sets 1, 2 and 3 [C1]")
