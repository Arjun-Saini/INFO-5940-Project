"""solve_with_checks: the single way to get a schedule (US-03, US-04, US-07, US-08)."""

from __future__ import annotations

from datetime import time

import pytest

from app.models.agent import ToolFailure
from app.models.planning import SolveResult
from app.tools import checker, solver
from tests.eligibility.build import Term, course, needs, request, section, topic, uncertain


def courses_of(result: SolveResult) -> list[set[str]]:
    return [set(s.course_ids) for s in result.schedules]


def free_hours(*course_ids: str, **fields) -> list:
    """Courses that never conflict with each other."""
    days = ["Mon", "Tue", "Wed", "Thu"]
    return [
        course(c, f"{days[i % 4]} {9 + i // 4}-{10 + i // 4}", **fields)
        for i, c in enumerate(course_ids)
    ]


def test_three_different_sets_of_courses(monkeypatch):  # DEC-08, DEC-22
    term = Term(monkeypatch, *free_hours("CS 2110", "CS 3110", "CS 4320", "CS 4410"))
    result = term.solve(request(8, 8, named=["CS 2110"]))
    assert [s.label for s in result.schedules] == ["A", "B", "C"]
    assert courses_of(result) == [
        {"CS 2110", "CS 4320"}, {"CS 2110", "CS 4410"}, {"CS 2110", "CS 3110"},
    ]  # fmt: skip
    assert [s.solver_chosen for s in result.schedules] == [["CS 4320"], ["CS 4410"], ["CS 3110"]]


def test_sections_vary_only_when_the_courses_run_out(monkeypatch):  # DEC-08
    term = Term(monkeypatch, course("CS 2110", "Mon 9-10", "Mon 9-10", "Tue 9-10", "Wed 9-10"))
    result = term.solve(request(named=["CS 2110"]))
    # 001 and 002 meet at the same time, so they are one choice.
    assert sorted(s.sections[0].section_id[-3:] for s in result.schedules) == ["001", "003", "004"]


def test_a_smaller_schedule_does_not_hide_larger_ones(monkeypatch):
    """Found by the property tests: excluding one schedule's sections excluded every schedule
    that contained them."""
    term = Term(
        monkeypatch, course("CS 1110", "Tue 9-10", credits=3),
        *(course(c, "Wed 9-10", credits=1) for c in ("CS 2110", "CS 3110", "CS 4780")),
        records=[uncertain("CS 3110"), uncertain("CS 4780")],
    )  # fmt: skip
    result = term.solve(request(2, 7, target=4))
    assert len(result.schedules) == 3
    assert courses_of(result)[:2] == [{"CS 1110", "CS 2110"}, {"CS 1110"}]


def test_equally_good_schedules_come_in_course_code_order(monkeypatch):
    """Left to itself, the solver picks among ties differently on different machines."""
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    codes = [f"CS 4{n}0" for n in range(10, 34)]
    term = Term(
        monkeypatch,
        *(
            course(c, *(f"{days[(i + k) % 5]} {9 + i % 7}-{10 + i % 7}" for k in (2, 0, 1)))
            for i, c in enumerate(codes)
        ),
    )
    result = term.solve(request(12, 12))
    assert [s.course_ids for s in result.schedules] == [
        ["CS 4100", "CS 4110", "CS 4120"],
        ["CS 4100", "CS 4110", "CS 4130"],
        ["CS 4100", "CS 4110", "CS 4140"],
    ]
    for schedule in result.schedules:
        assert [s.section_id[-3:] for s in schedule.sections] == ["001", "001", "001"]


def test_fill_courses(monkeypatch):  # DEC-22, DEC-27, DEC-30, DEC-35
    term = Term(
        monkeypatch,
        *free_hours("CS 2110", "CS 3110"),
        course("CS 4820", "Wed 9-10", cross_listings=["CS 5820"]),
        course("CS 5820", "Wed 10-11"),
        course("CS 4999", sections=[section("CS 4999-001", component="IND")]),
        course("CS 4998", sections=[section("CS 4998-001", component="SEM")]),
        course("CS 4789", "Thu 9-10"),
        course("CS 1112", "Thu 11-12", forbidden_overlaps=["CS 1110"]),
        records=[needs("CS 4789", "CS 9998")],
    )
    result = term.solve(request(4, 4, excluded=["CS 3110"]), completed=["CS 4820", "CS 1110"])
    assert courses_of(result) == [{"CS 2110"}]
    # Naming a course lifts the limits on what the solver may choose by itself.
    for course_id in ("CS 5820", "CS 4999", "CS 4820", "CS 1112"):
        named = term.solve(request(4, 4, named=[course_id]), completed=["CS 4820", "CS 1110"])
        assert courses_of(named) == [{course_id}]
        assert named.schedules[0].solver_chosen == []


def test_prefers_certain_courses_and_lists_the_uncertain_ones(monkeypatch):  # DEC-14, FR-ELG-05
    term = Term(
        monkeypatch, *free_hours("CS 2110", "CS 4782"), course(
            "CS 3110", "Wed 9-10", enrollment_note="Enrollment limited to: CS majors"),
        records=[uncertain("CS 4782", "CS 4780 or permission of instructor")],
    )  # fmt: skip
    result = term.solve(request(8, 8))
    assert courses_of(result)[0] == {"CS 2110", "CS 3110"}
    assert result.schedules[0].conditions == []
    assert [(n.course_id, n.text) for n in result.schedules[0].enrollment_notes] == [
        ("CS 3110", "Enrollment limited to: CS majors")
    ]
    for schedule in result.schedules[1:]:
        (condition,) = schedule.conditions
        assert condition.course_id == "CS 4782"
        assert condition.source_text == "CS 4780 or permission of instructor"
        assert condition.reason == "wording not expressible: 'instructor'"


def test_preferences_order_but_never_forbid(monkeypatch):  # FR-ELG-06
    term = Term(
        monkeypatch, course("CS 2110", "Fri 9-10"), course("CS 1110", "Mon 9-10"),
        course("CS 3110", "Fri 11-12"),
    )  # fmt: skip
    result = term.solve(request(4, 8, free=["Fri"], target=4))
    assert courses_of(result)[0] == {"CS 1110"}
    assert result.schedules[0].preferences_met == ["No class on Fri", "4 credits"]
    only = term.solve(request(4, 4, named=["CS 2110"], free=["Fri", "Mon"]))
    assert only.schedules[0].preferences_met == ["No class on Mon"]


def test_variable_credits_count_as_the_minimum(monkeypatch):
    term = Term(monkeypatch, course("CS 2110", "Mon 9-10", credits=1, credits_max=4))
    assert term.solve(request(1, 1, named=["CS 2110"])).schedules[0].credits == 1
    assert term.solve(request(4, 4, named=["CS 2110"])).kind == "infeasible"


# --- Changing a schedule (US-07)


@pytest.fixture
def change(monkeypatch):
    term = Term(
        monkeypatch, course("CS 2110", "Mon 8-9", "Mon 10-11", "Fri 8-9"),
        course("CS 3110", "Tue 9-10", "Tue 11-12"), course("CS 3410", "Wed 9-10"),
        course("CS 4320", "Thu 9-10"), course("CS 4410", "Thu 11-12", "Fri 11-12"),
    )  # fmt: skip
    working = term.schedule("CS 2110-001", "CS 3110-002", "CS 3410-001")
    return term, working


def test_a_swap_keeps_everything_else(change):
    term, working = change
    result = term.solve(request(12, 12), working=working, replace_sections=["CS 2110-001"])
    ids = [{s.section_id for s in schedule.sections} for schedule in result.schedules]
    assert ids == [{"CS 2110-002", "CS 3110-002", "CS 3410-001"},
                   {"CS 2110-003", "CS 3110-002", "CS 3410-001"}]  # fmt: skip


def test_a_swap_with_no_alternative_says_so(change):
    term, working = change
    result = term.solve(request(12, 12), working=working, replace_sections=["CS 3410-001"])
    assert result.kind == "infeasible"
    assert result.conflicts == ["CS 3410 has no other section that fits."]
    with pytest.raises(ToolFailure, match="isn't in the current schedule"):
        term.solve(request(12, 12), working=working, replace_sections=["CS 4320-001"])


def test_a_new_limit_changes_as_little_as_possible(change):
    term, working = change
    late = request(12, 12, earliest_start=time(9))
    result = term.solve(late, working=working, exclude=["CS 1110"])
    assert courses_of(result) == [{"CS 2110", "CS 3110", "CS 3410"}]
    assert "CS 3110-002" in {s.section_id for s in result.schedules[0].sections}
    # Without a change, the kept schedule does not limit a new request.
    assert len(set(map(frozenset, courses_of(term.solve(late, working=working))))) == 3


def test_the_students_own_section_is_kept_over_another_at_the_same_time(monkeypatch):
    term = Term(
        monkeypatch, course("CS 2110", "Mon 9-10", "Mon 9-10"), course("CS 1110", "Tue 9-10")
    )
    working = term.schedule("CS 2110-002")
    result = term.solve(request(8, 8), working=working, pin=["CS 1110"])
    assert "CS 2110-002" in {s.section_id for s in result.schedules[0].sections}


def test_a_swapped_course_stays_even_if_its_credits_are_not_needed(change):
    term, working = change
    result = term.solve(
        request(4, 18, named=["CS 3110"]), working=working, replace_sections=["CS 2110-001"]
    )
    assert "CS 2110" in result.schedules[0].course_ids
    assert result.schedules[0].solver_chosen == ["CS 2110"]


# --- When there is no schedule (US-08): only causes that one fact proves


CAUSES = [
    (request(named=["CS 4789"]), "You haven't met the prerequisites for CS 4789."),
    (
        request(named=["CS 2110"], no_days=["Mon"]),
        "Every way to take CS 2110 breaks a limit on days or times.",
    ),
    (request(named=["CS 9000"]), "The catalog has no workable set of sections for CS 9000."),
    (request(named=["CS 3780", "CS 5780"]), "CS 3780 and CS 5780 can't be taken together."),
    (
        request(topics=[topic("ml", 2, "CS 3780", "CS 4789")]),
        "Only 1 of the selected ml courses is possible, and you asked for 2.",
    ),
    (
        request(topics=[topic("ml", 1, "CS 4789")]),
        "None of the selected ml courses is possible, and you asked for 1.",
    ),
    (
        request(4, 6, named=["CS 2110", "CS 3110"]),
        "The courses you named add up to 8 credits, over your maximum of 6.",
    ),
]


@pytest.fixture
def blocked(monkeypatch) -> Term:
    return Term(
        monkeypatch, course("CS 2110", "Mon 9-10"), course("CS 3110", "Mon 9-10"),
        course("CS 3780", "Tue 9-10"), course("CS 4789", "Wed 9-10"),
        course("CS 5780", "Thu 9-10", cross_listings=["CS 3780"]), course("CS 9000"),
        records=[needs("CS 4789", "CS 9998")],
    )  # fmt: skip


@pytest.mark.parametrize("asked, cause", CAUSES)
def test_a_proven_cause_is_named(blocked, asked, cause):
    result = blocked.solve(asked)
    assert result.kind == "infeasible" and result.conflicts == [cause]


def test_a_cause_is_never_guessed(blocked):
    result = blocked.solve(request(named=["CS 2110", "CS 3110"]))  # they overlap
    assert result.kind == "infeasible" and result.conflicts == []
    assert blocked.solve(request(17, 18)).conflicts == []


def test_prerequisites_that_stopped_being_met(blocked):
    working = blocked.schedule("CS 4789-001")
    result = blocked.solve(request(), working=working, replace_sections=["CS 4789-001"])
    assert result.conflicts[0] == "You haven't met the prerequisites for CS 4789."


# --- When something goes wrong


def test_out_of_time(blocked, monkeypatch):
    asked = request(named=["CS 2110"])
    assert solver.solve(blocked.problem(asked), 0).kind == "timeout"

    real, calls = solver.cp_model.CpSolver.solve, []

    def second_never_finishes(self, model):
        calls.append(1)
        return real(self, model) if len(calls) == 1 else solver.cp_model.UNKNOWN

    monkeypatch.setattr(solver.cp_model.CpSolver, "solve", second_never_finishes)
    found = blocked.solve(asked)
    assert found.kind == "schedules" and len(found.schedules) == 1


def test_a_schedule_that_fails_the_check_is_never_shown(blocked, monkeypatch, caplog):  # FR-ELG-08
    """The solver is made to ignore the named course, as in the US-03 criterion."""
    asked = request(named=["CS 3780"])
    good = blocked.schedule("CS 3780-001")
    bad = blocked.schedule("CS 2110-001", chosen=["CS 2110"])
    made = SolveResult(kind="schedules", schedules=[bad, good.model_copy(update={"label": "B"})])
    monkeypatch.setattr(solver, "solve", lambda *_: made)
    result = blocked.solve(asked)
    assert courses_of(result) == [{"CS 3780"}] and result.schedules[0].label == "A"
    assert result.rejected == ["A: SCH-06: CS 3780 was asked for but is missing"]

    made.schedules = [bad]
    with pytest.raises(ToolFailure) as caught:
        blocked.solve(asked)
    assert caught.value.error.kind == "failed"  # not "no schedule exists"


def test_every_schedule_is_checked(blocked, monkeypatch):
    seen = []
    real = checker.check
    monkeypatch.setattr(checker, "check", lambda s, p: seen.append(s) or real(s, p))
    assert len(blocked.solve(request(4, 8)).schedules) == len(seen) > 1


def test_requirement_categories_are_refused(blocked):  # DEC-28
    with pytest.raises(ToolFailure, match="aren't supported yet"):
        blocked.solve(request(required_categories=["CS core"]))
