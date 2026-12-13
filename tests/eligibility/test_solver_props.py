"""The solver, the checker and a try-everything reference must agree (NFR-TEST-05(a), (b))."""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st

from app.db import courses_repo, derived_repo
from app.models.agent import AgentContext
from app.models.planning import (
    ConstraintChanges,
    Schedule,
    SoftPreferences,
    SolveProblem,
    SolveResult,
)
from app.tools import checker, planning
from tests import strategies
from tests.eligibility import reference

# More examples than the default: one run has to reach many combinations of rules.
slow = settings(
    max_examples=400, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large]
)


@st.composite
def cases(draw, may_change=True):
    """A term, a request, and sometimes a schedule that the request changes."""
    courses, records = draw(strategies.terms())
    request, completed = draw(strategies.requests_in(courses))
    changes, working = ConstraintChanges(), None
    if may_change and draw(st.booleans()):
        sections = [
            draw(st.sampled_from(c.sections))
            for c in draw(st.lists(st.sampled_from(courses), unique_by=lambda c: c.course_id,
                                   min_size=1, max_size=3))
        ]  # fmt: skip
        working = Schedule(label="A", sections=sections, credits=0)
        swap = draw(st.sampled_from([[], [sections[0].section_id]]))
        changes = ConstraintChanges(replace_sections=swap, exclude=["MATH 9999"])
    context = AgentContext(session_id="t", completed_courses=completed, working_schedule=working)
    return courses, records, request, changes, context


def run(case, request=None) -> tuple[SolveResult, SolveProblem]:
    courses, records, original, changes, context = case
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(courses_repo, "all_courses", lambda: courses)
        patch.setattr(derived_repo, "get_prereqs", lambda ids: {c: records[c] for c in ids})
        problem = planning._problem(request or original, changes, context)
        return planning.solve_with_checks(request or original, changes, context), problem


@slow
@given(cases())
def test_the_solver_agrees_with_trying_everything(case):
    result, problem = run(case)
    options = reference.every_schedule(problem)
    event(f"{len(result.schedules)} schedules, changing: {bool(problem.current)}")
    assert result.rejected == []
    assert (result.kind == "infeasible") == (not options), result.conflicts
    if not options:
        return

    found = [reference.picked_in(s) for s in result.schedules]
    assert all(reference.valid(problem, f) for f in found)
    for schedule, f in zip(result.schedules, found, strict=True):
        assert sorted(schedule.solver_chosen) == sorted(reference.added(problem, f))

    # The first is the best there is, and the rest are in order.
    costs = [reference.cost(problem, f) for f in found]
    assert costs[0] == min(reference.cost(problem, o) for o in options)
    assert costs == sorted(costs)

    # Ties go to the first by course code.
    tied = [o for o in options if reference.cost(problem, o) == costs[0]]
    assert sorted(found[0]) == min(sorted(o) for o in tied)

    # As many different sets of courses as exist, up to three. Then different times.
    closest = min(reference.kept_cost(problem, o) for o in options)
    allowed = [o for o in options if reference.kept_cost(problem, o) == closest]
    sets = {tuple(o) for o in allowed}
    assert len({tuple(sorted(f)) for f in found}) == min(3, len(sets))
    assert len({reference.look(f) for f in found}) == len(found)
    if len(sets) < 3:
        event(f"only {len(sets)} sets of courses, {len(found)} schedules")
        assert len(found) == min(3, len({reference.look(o) for o in allowed}))


@slow
@given(cases(), st.data())
def test_the_checker_agrees_with_the_reference_on_any_schedule(case, data):
    """Not only on what the solver makes: here the schedules are arbitrary."""
    _, problem = run(case)
    picked = {}
    for course_id in data.draw(
        st.lists(st.sampled_from(sorted(problem.courses)), unique=True, min_size=1, max_size=4)
    ):
        course = problem.courses[course_id]
        group = data.draw(st.sampled_from([s.enroll_group for s in course.sections]))
        mine = [s for s in course.sections if s.enroll_group == group]
        picked[course_id] = tuple(
            data.draw(st.sampled_from([s for s in mine if s.component == kind]))
            for kind in sorted({s.component for s in mine})
        )
    schedule = Schedule(
        label="A",
        sections=[s for group in picked.values() for s in group],
        credits=sum(problem.courses[c].credits_min for c in picked),
        solver_chosen=reference.added(problem, picked),
    )
    expected = reference.valid(problem, picked)
    event(f"valid: {expected}")
    assert checker.check(schedule, problem).ok == expected


@slow
@given(cases(may_change=False), strategies.soft)
def test_preferences_never_change_what_is_possible(case, soft):
    request = case[2]
    plain = request.model_copy(update={"soft": SoftPreferences()})
    picky = request.model_copy(update={"soft": soft})
    assert run(case, plain)[0].kind == run(case, picky)[0].kind


@slow
@given(cases(), st.randoms(use_true_random=False))
def test_the_same_request_gives_the_same_answer(case, random):
    """In whatever order the catalog arrives. The solver's own choice between equally good
    schedules changes with the order, and with the machine."""
    courses, *rest = case
    shuffled = [c.model_copy(update={"sections": random.sample(c.sections, len(c.sections))})
                for c in random.sample(courses, len(courses))]  # fmt: skip
    assert run(case)[0] == run((shuffled, *rest))[0]


@slow
@given(cases())
def test_models_survive_json(case):
    result, problem = run(case)
    assert SolveResult.model_validate_json(result.model_dump_json()) == result
    assert SolveProblem.model_validate_json(problem.model_dump_json()) == problem
