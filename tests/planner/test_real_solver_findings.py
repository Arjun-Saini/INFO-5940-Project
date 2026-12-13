"""What went wrong in the first conversations with the real solver (2026-12-13).

The numbers are the findings in u3-real-solver-code-generation-plan.md. The model's tool calls are
the recorded ones, with courses from the test catalog.
"""

from __future__ import annotations

import re
from datetime import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app import service
from app.agents import planner
from app.models.agent import ToolFailure
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    EnrollmentNote,
    Interpretation,
    Schedule,
    SolveResult,
)
from app.state import load_state
from app.tools import planning
from app.tools.solve_tool import SolveScheduleInput
from tests import strategies
from tests.fakes import catalog, session
from tests.fakes.llm import call, say
from tests.fakes.planning import canned, schedule
from tests.fakes.session import SESSION


@pytest.fixture
def kept(storage):
    """A kept schedule (CS 4780, 4740, 4820), from a plan that named CS 4820."""
    state = session.kept(hard={"no_days": ["Fri"]}, inclusions=["CS 4820"])
    state.completed_courses = ["CS 2110", "CS 2800"]
    storage.states[SESSION] = state.model_dump_json()
    return state


def plan(model, text, **draft):
    model.route("plan_schedule")
    model.replies = [say("ok")]
    model.draft(**draft)
    return service.handle_message(SESSION, text)


def refine(model, text, **arguments):
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", **arguments), *[say("Done")] * 3]
    return service.handle_message(SESSION, text)


# --- F1, BR-20


def test_graduate_courses_are_listed_but_not_selected(model, monkeypatch):
    catalog.install(monkeypatch, real=True)
    ml = [{"phrase": "ML electives", "tag": "ml", "count": 2}]
    listed = plan(model, "2 ML electives", topics=ml).interpretation.topic_sets[0].courses
    assert any(int(c.course_id[-4:]) >= 5000 for c in listed)
    chosen = [c for c in listed if c.selected]
    assert chosen and all(int(c.course_id[-4:]) < 5000 and not c.uncertain for c in chosen)


# --- F2, BR-19


def test_a_new_wish_is_added_to_the_plan(model, kept):
    response = plan(model, "I also want CS 4320", include_courses=["CS 4320"])
    assert response.interpretation.inclusions == ["CS 4820", "CS 4320"]
    assert response.interpretation.hard.no_days == ["Fri"]
    assert "added this to your earlier plan" in response.reply


@pytest.mark.parametrize("text", ["start over, I want CS 4320", "make a new schedule with CS 4320"])
def test_starting_over_clears_the_plan(model, kept, text):
    after = plan(model, text, include_courses=["CS 4320"]).interpretation
    assert after.inclusions == ["CS 4320"] and after.hard.no_days == []


def test_the_student_s_choice_of_topic_courses_is_kept(model, storage, kept):
    ml = [{"phrase": "ML electives", "tag": "ml", "count": 2}]
    first = plan(model, "2 ML electives", topics=ml).interpretation
    first.topic_sets[0].courses[0].selected = not first.topic_sets[0].courses[0].selected
    state = load_state(SESSION)
    state.interpretation = first
    storage.states[SESSION] = state.model_dump_json()
    again = plan(model, "3 ML electives", topics=[ml[0] | {"count": 3}]).interpretation
    assert again.topic_sets[0].count == 3
    assert again.topic_sets[0].courses == first.topic_sets[0].courses


@given(strategies.interpretations, strategies.interpretations)
def test_adding_to_a_plan_never_loses_an_earlier_limit(before, new):
    after = planner._add_to(before, new)
    assert {*before.hard.no_days, *new.hard.no_days} == set(after.hard.no_days)
    for name in ("earliest_start", "latest_end"):
        latest = getattr(new.hard, name) or getattr(before.hard, name)
        assert getattr(after.hard, name) == latest
    assert set(before.hard.required_categories) <= set(after.hard.required_categories)
    assert set(before.inclusions) - set(new.exclusions) <= set(after.inclusions)
    assert set(before.exclusions) - set(new.inclusions) <= set(after.exclusions)
    assert {*new.inclusions} <= {*after.inclusions} and {*new.exclusions} <= {*after.exclusions}
    assert not set(after.inclusions) & set(after.exclusions)
    assert set(before.soft.free_days) <= {*after.soft.free_days, *after.hard.no_days}
    assert after.soft.low_workload >= before.soft.low_workload
    assert after.credit_range == (
        before.credit_range if new.credit_range.is_default else new.credit_range
    )


# --- F3, F6, BR-08


def test_fewer_credits_does_not_drop_a_course(model, solver, kept):
    refine(model, "keep it under 13 credits", credit_max=13, drop_courses=["CS 4820"])
    _, changes, _ = solver.calls[0]
    assert changes.exclude == [] and changes.set_credit_range.max == 13
    assert load_state(SESSION).interpretation.inclusions == ["CS 4820"]


@pytest.mark.parametrize(
    "text, arguments, pinned, dropped",
    [
        ("replace CS 4740 with something else", {"drop_courses": ["CS 4740"]}, [], ["CS 4740"]),
        ("drop CS 4740", {"drop_courses": ["CS 4740", "CS 4820"]}, [], ["CS 4740"]),
        ("drop the NLP class", {"drop_courses": ["CS 4740"]}, [], ["CS 4740"]),
        ("add CS 4320", {"add_courses": ["CS 4320", "CS 4410"]}, ["CS 4320"], []),
    ],
)
def test_courses_the_student_asked_to_change(model, solver, kept, text, arguments, pinned, dropped):
    refine(model, text, **arguments)
    _, changes, _ = solver.calls[0]
    assert (changes.pin, changes.exclude) == (pinned, dropped)


# --- F4, F9, BR-21, BR-24


def test_a_refinement_says_what_really_changed(model, solver, kept):
    """The model said CS 3780 was dropped. It was not, and CS 4320 was."""
    solver.result = SolveResult(
        kind="schedules", schedules=[schedule("A", "CS 4780-001", "CS 4782-001", "CS 4820-001")]
    )
    model.route("refine_schedule")
    claim = "The course CS 4780-001 LEC was dropped, and CS 4782-001 was added instead."
    model.replies = [call("solve_schedule", credit_max=13), say(claim)]
    reply = service.handle_message(SESSION, "keep it under 13 credits").reply
    assert "takes out CS 4740; adds CS 4782." in reply
    assert "dropped" not in reply and "CS 4780" not in reply


def test_a_refinement_still_says_what_to_confirm(model, solver, kept):  # FR-ELG-05
    solver.result = SolveResult(kind="schedules", schedules=canned()[1:2])
    reply = refine(model, "no Mondays", no_class_days=["Mon"]).reply
    assert "Check these prerequisites" in reply and "CS 4782: " in reply


def test_the_same_courses_at_other_times():
    both = [
        schedule("A", "CS 4780-001", "CS 4820-001"),
        schedule("B", "CS 4780-002", "CS 4820-001"),
    ]
    reply = planner.explain(SolveResult(kind="schedules", schedules=both))
    assert "2 schedules with the same courses at different times" in reply
    assert "CS 4780-002" in reply and "CS 4820-001" not in reply


def test_enrollment_notes_and_chosen_courses_are_shown():  # DEC-34, US-03
    one = canned()[0].model_copy(
        update={
            "solver_chosen": ["CS 4740"],
            "preferences_met": ["Fri free"],
            "enrollment_notes": [EnrollmentNote(course_id="CS 4780", text="Limited to [CS](x)")],
        }
    )
    reply = planner.explain(SolveResult(kind="schedules", schedules=[one]))
    assert "I chose CS 4740 to reach your credits." in reply and "Fri free" in reply
    assert "- CS 4780: Limited to \\[CS\\](x)" in reply  # catalog text cannot make a link


_every_section = [s.section_id for c in catalog.all_courses().values() for s in c.sections]
some_sections = st.lists(st.sampled_from(_every_section), unique=True, min_size=1, max_size=8)
proposals = st.lists(some_sections, min_size=1, max_size=3).map(
    lambda sets: [schedule(label, *ids) for label, ids in zip("ABC", sets, strict=False)]
)


def _bullets(reply: str) -> list[str]:
    return [line for line in reply.splitlines() if line.startswith("- **Schedule")]


@given(proposals)
def test_the_comparison_matches_the_schedules(schedules):
    reply = planner.explain(SolveResult(kind="schedules", schedules=schedules))
    bullets = _bullets(reply)
    assert len(bullets) == len(schedules)
    shared = set.intersection(*(set(s.course_ids) for s in schedules))
    same = all(set(s.course_ids) == shared for s in schedules)
    for line, one in zip(bullets, schedules, strict=True):
        assert line.startswith(f"- **Schedule {one.label}**, {one.credits:g} credits:")
        if len(schedules) == 1 or not same:
            assert re.findall(r"CS \d{4}", line) == one.course_ids
    if " have " in reply.splitlines()[0]:
        assert set(re.findall(r"CS \d{4}", reply.splitlines()[0])) == shared


def _applied(before: Schedule, line: str) -> set[str]:
    """The starting schedule's sections and whole courses, after the changes in the reply."""
    have = {s.section_id for s in before.sections} | set(before.course_ids)
    for part in line.split("credits: ")[1].split("; "):
        gone, _, got = part.partition(" to CS ") if part.startswith("moves") else (
            (part, "", "") if part.startswith("takes out") else ("", "", part)
        )  # fmt: skip
        pattern = r"CS \d{4}(?:-\d{3})?"
        have -= set(re.findall(pattern, gone))
        have |= set(re.findall(pattern, f"CS {got}" if part.startswith("moves") else got))
    return have


@given(some_sections, some_sections)
def test_the_changes_lead_to_the_new_schedule(old, new):
    before, after = schedule("B", *old), schedule("A", *new)
    result = SolveResult(kind="schedules", schedules=[after])
    (line,) = _bullets(planner.explain(result, before))
    applied = _applied(before, line)
    assert {i for i in applied if "-" not in i} == set(after.course_ids)
    # Sections of courses that both have. A new course is listed as a whole.
    both = set(before.course_ids) & set(after.course_ids)
    assert {i for i in applied if i[:7] in both and "-" in i} == {i for i in new if i[:7] in both}


# --- F5, F10, BR-18


@pytest.mark.parametrize(
    "text, course, parts",
    [
        ("Can I take CS 3110?", "CS 3110", ["Yes, you meet", "CS 2110 completed"]),
        ("am I eligible for CS 4780", "CS 4780", ["Not yet", "MATH 1920 not completed"]),
        ("Do I have the prereqs for CS 4410?", "CS 4410", ["need to confirm", "permission of"]),
    ],
)
def test_eligibility_is_answered_without_the_model(model, kept, text, course, parts):
    model.route("ask_course_info", scope="catalog", courses=[course])
    reply = service.handle_message(SESSION, text).reply
    assert all(part in reply for part in [*parts, "The catalog says", planner.NOT_CHECKED])
    assert len(model.seen) == 1  # only the router


def test_other_catalog_questions_still_get_the_student_s_result(model, kept):
    model.route("ask_course_info", scope="catalog", courses=["CS 4780"])
    model.replies = [say("It is about learning from data.")]
    service.handle_message(SESSION, "What is CS 4780 about?")
    assert "this student: unmet" in model.seen[-1]["messages"][-1]["content"]


# --- F7, BR-02


@pytest.mark.parametrize(
    "value, expected",
    [("CS 4780-001 LEC", "CS 4780-001"), ("CS 4780-001 LEC Tue Thu 8:05 AM", "CS 4780-001")],
)
def test_a_section_may_be_followed_by_its_type(value, expected):
    assert SolveScheduleInput(replace_sections=[value]).replace_sections == [expected]


@pytest.mark.parametrize(
    "value, expected",
    [("9:00 AM", time(9)), ("9am", time(9)), ("12 pm", time(12)), ("5:30 p.m.", time(17, 30))],
)
def test_times_may_be_written_with_am_and_pm(value, expected):
    assert SolveScheduleInput(no_class_before=value).no_class_before == expected


@pytest.mark.parametrize(
    "arguments",
    [
        {"replace_sections": ["CS 4780"]},
        {"replace_sections": ["CS 4780-001; CS 4740-001"]},
        {"no_class_before": "13:00 PM"},
        {"no_class_before": "early"},
    ],
)
def test_anything_else_is_still_refused(arguments):
    with pytest.raises(ValueError):
        SolveScheduleInput(**arguments)


def test_an_unknown_argument_is_answered_with_the_valid_names(model, solver, kept):  # G1
    model.route("refine_schedule")
    model.replies = [
        call("solve_schedule", max_credits=13), call("solve_schedule", credit_max=13), say("Done"),
    ]  # fmt: skip
    service.handle_message(SESSION, "keep it under 13 credits")
    assert "credit_max" in model.seen[2]["messages"][-1]["content"]
    assert len(solver.calls) == 1


# --- F8, BR-22


def test_before_one_is_kept_changes_start_from_schedule_a(solver, storage):
    storage.states[SESSION] = session.planned().model_dump_json()
    service.apply_changes(SESSION, ConstraintChanges(pin=["CS 4320"]))
    assert solver.calls[0][2].working_schedule == canned()[0]


# --- BR-23, FR-ELG-08


def test_rejected_schedules_are_traced(solver, storage):
    solver.result = SolveResult(kind="schedules", schedules=canned()[:1], rejected=["B: overlap"])
    request = Interpretation(credit_range=CreditRange(min=12, max=18))
    service.solve_confirmed(SESSION, request)
    assert _solve_span(storage)["attrs"]["rejected"] == ["B: overlap"]


def test_rejected_schedules_are_traced_when_none_are_left(monkeypatch, storage):
    def rejects(*_):
        raise ToolFailure("failed", "Every schedule failed.", rejected=["A: overlap"])

    monkeypatch.setattr(planning, "solve_with_checks", rejects)
    with pytest.raises(Exception, match="."):
        service.solve_confirmed(SESSION, Interpretation(credit_range=CreditRange(min=12, max=18)))
    assert _solve_span(storage)["attrs"]["rejected"] == ["A: overlap"]


def _solve_span(storage):
    spans = storage.traces[-1]["data"]["spans"]
    return next(s for s in spans if s["name"] == "solve_with_checks")
