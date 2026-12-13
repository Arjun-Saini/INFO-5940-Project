"""One planted violation for every hard rule (US-03, NFR-TEST-05(b))."""

from __future__ import annotations

from datetime import date, time

import pytest

from app.tools import checker
from tests.eligibility.build import Term, course, needs, request, section, topic, uncertain


@pytest.fixture
def term(monkeypatch) -> Term:
    return Term(
        monkeypatch,
        course("CS 1110", "Tue 9-10"),
        course("CS 1112", "Tue 11-12", forbidden_overlaps=["CS 1110"]),
        course("CS 2110", "Mon 9-10", "Fri 9-10"),
        course("CS 3110", "Mon 9-11"),
        course("CS 3780", "Wed 9-10"),
        course(
            "CS 3410",
            sections=[
                section("CS 3410-001", "Thu 9-10"),
                section("CS 3410-201", "Thu 13-14", "LAB"),
                section("CS 3410-002", "Thu 10-11", group=2),
                section("CS 3410-202", "Thu 14-15", "LAB", group=2),
            ],
        ),
        course("CS 4789", "Wed 13-14"),
        course("CS 4820", "Wed 15-16"),
        course("CS 4999", sections=[section("CS 4999-001", component="IND")]),
        course("CS 5780", "Thu 15-16", cross_listings=["CS 3780"]),
        course("CS 6758", "Thu 16-17"),
        records=[needs("CS 4789", "CS 9998"), uncertain("CS 4820")],
    )


def broken(term, schedule, asked, **student) -> set[str]:
    report = checker.check(schedule, term.problem(asked, **student))
    assert report.ok == (not report.violations)
    return {v.split(":")[0] for v in report.violations}


ASKED = request(named=["CS 2110", "CS 3780"])


def test_a_good_schedule_passes(term):
    good = term.schedule("CS 2110-001", "CS 3780-001")
    assert broken(term, good, ASKED) == set()
    lab = term.schedule("CS 3410-001", "CS 3410-201", chosen=["CS 3410"])
    assert broken(term, lab, request()) == set()


def test_01_overlap(term):
    both = term.schedule("CS 2110-001", "CS 3110-001")
    assert broken(term, both, request(named=["CS 2110", "CS 3110"])) == {"SCH-01"}


@pytest.mark.parametrize(
    "first, second, clash",
    [
        ((date(2026, 8, 24), date(2026, 10, 9)), (date(2026, 10, 14), date(2026, 12, 7)), False),
        ((date(2026, 8, 24), date(2026, 10, 14)), (date(2026, 10, 14), date(2026, 12, 7)), True),
        ((date(2026, 8, 24), date(2026, 10, 9)), (date(2026, 10, 14), None), True),  # unknown
    ],
)
def test_01_dates(monkeypatch, first, second, clash):
    halves = [
        course(c, sections=[section(f"{c}-001", "Mon 9-10", start_date=a, end_date=b)])
        for c, (a, b) in [("CS 1110", first), ("CS 2110", second)]
    ]
    term = Term(monkeypatch, *halves)
    asked = request(named=["CS 1110", "CS 2110"])
    both = term.schedule("CS 1110-001", "CS 2110-001")
    assert broken(term, both, asked) == ({"SCH-01"} if clash else set())
    assert term.solve(asked).kind == ("infeasible" if clash else "schedules")


def test_02_sections(term):
    asked = request(named=["CS 3410"])
    assert broken(term, term.schedule("CS 3410-001"), asked) == {"SCH-02"}  # no lab
    mixed = term.schedule("CS 3410-001", "CS 3410-202")
    assert broken(term, mixed, asked) == {"SCH-02"}
    twice = term.schedule("CS 2110-001", "CS 2110-002")
    assert broken(term, twice, request(named=["CS 2110"])) == {"SCH-02"}

    moved = term.schedule("CS 2110-001", "CS 3780-001")
    moved.sections[0] = section("CS 2110-001", "Thu 9-10")
    assert broken(term, moved, ASKED) == {"SCH-02"}
    invented = moved.model_copy(update={"sections": [section("CS 9999-001", "Mon 9-10")]})
    assert broken(term, invented, ASKED) == {"SCH-02"}


def test_03_credits(term):
    good = term.schedule("CS 2110-001", "CS 3780-001")
    assert broken(term, good, request(9, 18, named=["CS 2110", "CS 3780"])) == {"SCH-03"}
    assert broken(term, good, request(1, 7, named=["CS 2110", "CS 3780"])) == {"SCH-03"}
    assert broken(term, good.model_copy(update={"credits": 12}), ASKED) == {"SCH-03"}


@pytest.mark.parametrize(
    "limit", [{"no_days": ["Wed"]}, {"earliest_start": time(9, 30)}, {"latest_end": time(9, 30)}]
)
def test_04_days_and_times(term, limit):
    good = term.schedule("CS 3780-001")
    assert broken(term, good, request(named=["CS 3780"], **limit)) == {"SCH-04"}


def test_05_unmet_or_excluded(term):
    schedule = term.schedule("CS 4789-001")
    assert broken(term, schedule, request(named=["CS 4789"])) == {"SCH-05"}
    schedule = term.schedule("CS 3780-001", chosen=["CS 3780"])
    assert broken(term, schedule, request(excluded=["CS 3780"])) == {"SCH-05"}


def test_06_a_named_course_is_missing(term):
    assert broken(term, term.schedule("CS 2110-001"), ASKED) == {"SCH-06"}


def test_07_topics(term):
    ml = topic("ml", 1, "CS 3780", "CS 2110")
    one, two = term.schedule("CS 3780-001"), term.schedule("CS 2110-001", "CS 3780-001")
    assert broken(term, one, request(topics=[ml])) == set()
    assert broken(term, two, request(topics=[ml])) == {"SCH-07"}  # one too many
    assert broken(term, one, request(topics=[topic("ml", 2, "CS 3780", "CS 2110")])) == {"SCH-07"}
    # A course the student named may be extra, or may count.
    assert broken(term, two, request(topics=[ml], named=["CS 2110"])) == set()
    assert broken(term, one, request(topics=[ml], named=["CS 3780"])) == set()
    # One course cannot count twice.
    ai = topic("ai", 1, "CS 3780")
    assert broken(term, one, request(topics=[ml, ai])) == {"SCH-07"}
    assert broken(term, two, request(topics=[ml, ai])) == set()


def test_08_and_09_twins_and_overlaps(term):
    twins = term.schedule("CS 3780-001", "CS 5780-001")
    assert broken(term, twins, request(named=["CS 3780", "CS 5780"])) == {"SCH-08"}
    overlaps = term.schedule("CS 1110-001", "CS 1112-001")
    assert broken(term, overlaps, request(named=["CS 1110", "CS 1112"])) == {"SCH-08"}

    for done, course_id in [
        ("CS 3780", "CS 3780"), ("CS 5780", "CS 3780"), ("CS 1110", "CS 1112"),
        ("CS 1112", "CS 1110"),
    ]:  # fmt: skip
        again = term.schedule(f"{course_id}-001", chosen=[course_id])
        assert broken(term, again, request(), completed=[done]) == {"SCH-09"}
        # Selecting it in a topic set is not naming it.
        in_topic = again.model_copy(update={"solver_chosen": []})
        asked = request(topics=[topic("ml", 1, course_id)])
        assert broken(term, in_topic, asked, completed=[done]) == {"SCH-09"}
        assert broken(term, in_topic, request(named=[course_id]), completed=[done]) == set()


def test_10_fill_pool(term):
    for course_id in ("CS 4999", "CS 6758"):  # independent study, and too high a level
        schedule = term.schedule(f"{course_id}-001", chosen=[course_id])
        assert broken(term, schedule, request()) == {"SCH-10"}
        assert broken(term, term.schedule(f"{course_id}-001"), request(named=[course_id])) == set()
    two = term.schedule("CS 2110-001", "CS 3780-001", chosen=["CS 3780"])
    assert broken(term, two, request(named=["CS 2110"])) == {"SCH-10"}  # 4 credits were enough
    assert broken(term, two, request(named=["CS 2110"], target=8)) == set()


def test_11_labels(term):
    schedule = term.schedule("CS 2110-001")
    assert broken(term, schedule, request()) == {"SCH-11"}
    labeled = term.schedule("CS 2110-001", chosen=["CS 2110"])
    assert broken(term, labeled, request(named=["CS 2110"])) == {"SCH-11"}


def test_12_swaps(term):
    student = {
        "working": term.schedule("CS 2110-001", "CS 3780-001"),
        "replace_sections": ["CS 2110-001"],
    }
    asked = request(named=["CS 3780"])
    swapped = term.schedule("CS 2110-002", "CS 3780-001", chosen=["CS 2110"])
    assert broken(term, swapped, asked, **student) == set()
    same = term.schedule("CS 2110-001", "CS 3780-001", chosen=["CS 2110"])
    assert broken(term, same, asked, **student) == {"SCH-12"}
    assert broken(term, term.schedule("CS 3780-001"), asked, **student) == {"SCH-12"}
