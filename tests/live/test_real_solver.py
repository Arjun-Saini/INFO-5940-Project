"""Whole conversations with the real models, the real solver and the FA26 data in data/.

Each test after the demo is a mistake the first run with the real solver made (findings F2 to F9 in
u3-real-solver-code-generation-plan.md).
"""

from __future__ import annotations

import os

import pytest

from app import service
from app.models.planning import ConstraintChanges
from app.state import load_state, save_state
from app.tools import planning
from tests.fakes import catalog
from tests.fakes.planning import Watched
from tests.fakes.session import SESSION

pytestmark = pytest.mark.live

JORDAN = ["CS 1110", "CS 2110", "CS 2800", "CS 3110", "CS 3410",
          "MATH 1910", "MATH 1920", "MATH 2940"]  # fmt: skip
DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 3700."


@pytest.fixture(autouse=True)
def real(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    catalog.install(monkeypatch, real=True)
    service.set_completed_courses(SESSION, JORDAN, [])


@pytest.fixture
def solves(monkeypatch) -> Watched:
    """The real solver. Records what it was asked."""
    watched = Watched(planning.solve_with_checks)
    monkeypatch.setattr(planning, "solve_with_checks", watched)
    return watched


def say(text):
    response = service.handle_message(SESSION, text)
    print(f"\n> {text}\n[{response.intent}] {response.reply}")
    return response


def courses(schedules):
    return [set(s.course_ids) for s in schedules]


@pytest.fixture
def kept():
    """CS 4820 and CS 3780, which the student asked for, and two systems courses."""
    plan = say("I want to take CS 4820 and CS 3780, and 2 systems courses.").interpretation
    service.solve_confirmed(SESSION, plan)
    service.keep_schedule(SESSION, "A")
    state = load_state(SESSION)
    assert state.interpretation.inclusions == ["CS 4820", "CS 3780"]
    state.turns = []  # each test starts its own conversation
    save_state(state)
    return state


def test_the_demo(solves):  # demo steps 1 to 6
    plan = say(DEMO).interpretation
    assert plan.hard.no_days == ["Fri"] and plan.inclusions == ["CS 3700"]
    assert {c.course_id for c in plan.topic_sets[0].courses if c.selected} == {
        "CS 3780", "CS 4744", "CS 4787", "CS 4789",
    }  # fmt: skip
    found = service.solve_confirmed(SESSION, plan)
    print(found.reply)
    assert courses(found.result.schedules) == [
        {"CS 3700", "CS 3780", "CS 4787", "CS 2024"},
        {"CS 3700", "CS 3780", "CS 4787", "CS 1710"},
        {"CS 3700", "CS 3780", "CS 4744", "CS 4210"},
    ]
    active = service.keep_schedule(SESSION, "A").active_schedule
    assert "CS 3780" in active.course_ids


@pytest.mark.parametrize("text", ["no Friday classes", "I also want CS 4414"])
def test_a_new_wish_never_loses_the_plan(kept, text):  # F2
    response = say(text)
    plan = response.interpretation
    assert set(plan.inclusions) >= {"CS 4820", "CS 3780"}
    assert [(t.tag, t.count) for t in plan.topic_sets] == [("systems", 2)]
    if response.intent == "plan_schedule":
        assert plan.hard.no_days == ["Fri"] or "CS 4414" in plan.inclusions


def test_fewer_credits_never_drops_a_course(kept, solves):  # F3
    response = say("keep it under 13 credits")
    assert solves.calls, "the solver was not called"
    assert all(changes.exclude == [] for _, changes, _ in solves.calls)
    assert set(load_state(SESSION).interpretation.inclusions) == {"CS 4820", "CS 3780"}
    # F9: the reply is about what really changed
    for schedule in response.schedules:
        line = next(x for x in response.reply.splitlines() if f"Schedule {schedule.label}**" in x)
        for course in set(kept.active_schedule.course_ids) ^ set(schedule.course_ids):
            assert course in line
        assert "CS 3780" not in line and "CS 4820" not in line


@pytest.mark.parametrize(
    "text, eligible",
    [("Can I take CS 4320?", True), ("Am I eligible for CS 4789?", False)],
)
def test_eligibility_questions_use_what_the_student_took(kept, text, eligible):  # F5
    response = say(text)
    assert response.intent == "ask_course_info"
    assert ("Yes, you meet" in response.reply) == eligible
    assert ("Not yet" in response.reply) != eligible


def test_replacing_a_course(kept, solves):  # F6
    old = next(c for c in kept.active_schedule.course_ids if c not in ("CS 4820", "CS 3780"))
    response = say(f"can you replace {old} with something else")
    assert response.schedules and all(old not in s.course_ids for s in response.schedules)


def test_swapping_a_discussion(kept, solves):  # F7
    was = next(s.section_id for s in kept.active_schedule.sections if s.component == "DIS")
    response = say("swap out my CS 4820 discussion")
    for schedule in response.schedules:
        assert set(schedule.course_ids) == set(kept.active_schedule.course_ids)
        assert was not in {s.section_id for s in schedule.sections}
    assert len(response.schedules) == 3


def test_a_limit_that_cannot_be_met_is_explained(kept, solves):
    response = say("no classes on Fridays please")
    if response.intent == "refine_schedule":
        assert "CS 4820 breaks a limit" in response.reply and not response.schedules


def test_pinning_before_keeping_changes_as_little_as_possible():  # F8, no model needed after this
    plan = say(DEMO).interpretation
    before = service.solve_confirmed(SESSION, plan).result.schedules[0]
    after = service.apply_changes(SESSION, ConstraintChanges(pin=["CS 2024"])).result.schedules[0]
    assert set(after.course_ids) == set(before.course_ids)
