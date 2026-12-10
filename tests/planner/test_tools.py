"""Tool contracts, ownership checks and refinement rules."""

from __future__ import annotations

from datetime import time

import pytest
from hypothesis import given
from pydantic import ValidationError

from app.models.agent import AgentContext, ToolFailure
from app.models.planning import (
    ConstraintChanges,
    CreditRange,
    HardConstraints,
    Interpretation,
)
from app.tools import ownership
from app.tools.courses import SearchCoursesInput, search_courses
from app.tools.deadlines import ExtractDeadlinesInput, extract_deadlines
from app.tools.export import ExportIcsInput, export_ics
from app.tools.materials import SearchMaterialsInput, search_materials
from app.tools.planning import apply_changes
from app.tools.prereqs import CheckPrereqsInput, check_prereqs
from app.tools.requirements import CheckRequirementsInput, check_requirements
from app.tools.solve_tool import SolveScheduleInput, solve_schedule
from tests import strategies
from tests.fakes import session

CONTEXT = session.kept().context("no Fridays")


def fails(kind, fn, *args):
    with pytest.raises(ToolFailure) as caught:
        fn(*args)
    assert caught.value.error.kind == kind
    return caught.value.error.message


# --- search_courses


def search(**args):
    return search_courses(SearchCoursesInput(**args), CONTEXT)


def test_search_by_code_topic_and_words():
    assert search(query="cs4780").courses[0].course_id == "CS 4780"
    assert "ml" in search(query="ML electives").courses[0].tags
    assert search(query="dynamic programming").courses[0].course_id == "CS 4820"


def test_results_show_prerequisites_and_flag_uncertain_tags():
    by_id = {c.course_id: c for c in search(query="machine learning").courses}
    assert by_id["CS 4780"].prerequisites == "CS 2110 or equivalent, and MATH 1920"
    assert by_id["CS 4786"].uncertain_tags == ["ml"]
    assert search(query="CS 4999").courses[0].prerequisites == "not provided by the catalog"
    assert search(query="CS 2800").courses[0].prerequisites == "none listed"


def test_filters():
    for course in search(query="programming", level=2000).courses:
        assert course.course_id.startswith("CS 2")
    days = search(query="machine learning", days=["Tuesday", "thu"]).courses
    assert {c.course_id for c in days} >= {"CS 4780", "CS 4786"}
    assert "CS 4740" not in {c.course_id for c in days}  # Monday and Wednesday


def test_no_results_is_distinct_from_bad_arguments():
    fails("no_match", lambda: search(query="underwater basket weaving"))
    with pytest.raises(ValidationError):
        SearchCoursesInput(query="x" * 201)


def test_sql_in_a_query_is_just_text():
    fails("no_match", lambda: search(query="'; DROP TABLE courses; --"))


# --- Ownership


def test_catalog_ids_must_exist():
    assert ownership.require_catalog_course("CS 4780").title
    assert ownership.require_catalog_section("CS 4780-002")
    fails("unknown_id", ownership.require_catalog_course, "CS 9999")
    fails("unknown_id", ownership.require_catalog_section, "CS 4780-099")


def test_only_active_courses_are_searchable():
    fails(
        "forbidden",
        search_materials,
        SearchMaterialsInput(queries=["late policy"], course_ids=["CS 2110"]),
        CONTEXT,
    )


def test_documents_are_refused_until_ownership_can_be_checked():
    other = SearchMaterialsInput(queries=["x"], document_ids=["someone-elses"])
    fails("forbidden", search_materials, other, CONTEXT)
    fails(
        "forbidden", extract_deadlines, ExtractDeadlinesInput(document_id="someone-elses"), CONTEXT
    )


# --- Contracts that teammates fill


def test_unbuilt_tools_say_so():
    fails("unavailable", check_prereqs, CheckPrereqsInput(course_id="CS 4780"), CONTEXT)
    fails("unavailable", check_requirements, CheckRequirementsInput(), CONTEXT)
    fails("unavailable", solve_schedule, SolveScheduleInput(no_class_days=["Fri"]), CONTEXT)
    fails("unavailable", search_materials, SearchMaterialsInput(queries=["x"]), CONTEXT)
    fails("unavailable", export_ics, ExportIcsInput(), CONTEXT)


def test_contracts_receive_session_data_from_the_context_not_the_model(monkeypatch):
    from app.tools import export, materials, prereqs

    seen = []
    monkeypatch.setattr(prereqs, "evaluate", lambda *a: seen.append(a[1:]))
    monkeypatch.setattr(export, "build", lambda *a: seen.append(a))
    monkeypatch.setattr(
        materials, "retrieve", lambda *a: materials.SearchMaterialsOutput(passages=[])
    )
    context = CONTEXT.model_copy(update={"completed_courses": ["CS 2110"]})
    check_prereqs(CheckPrereqsInput(course_id="CS 4780"), context)
    export_ics(ExportIcsInput(), context)
    assert seen == [(["CS 2110"], []), ("test-session", ["CS 4780", "CS 4740", "CS 4820"])]
    # an empty result is "no match", so the agent does not need to know the difference
    fails("no_match", search_materials, SearchMaterialsInput(queries=["x"]), context)


# --- solve_schedule


def test_solve_checks_everything_before_solving(solver):
    fails("missing_info", solve_schedule, SolveScheduleInput(), CONTEXT)
    fails("unknown_id", solve_schedule, SolveScheduleInput(add_courses=["CS 9999"]), CONTEXT)
    fails(
        "missing_info",
        solve_schedule,
        SolveScheduleInput(replace_sections=["CS 4780-002"]),  # real, but not in the schedule
        CONTEXT,
    )
    bare = AgentContext(session_id="s")
    fails("missing_info", solve_schedule, SolveScheduleInput(no_class_days=["Fri"]), bare)
    both = SolveScheduleInput(add_courses=["CS 4320"], drop_courses=["CS 4320"])
    fails("invalid_args", solve_schedule, both, CONTEXT)
    assert solver.calls == []


@pytest.mark.parametrize("field", ["credit_min", "credit_max"])
def test_absurd_credits_are_rejected(field):
    with pytest.raises(ValidationError):
        SolveScheduleInput(**{field: 500})


@pytest.mark.parametrize(
    "given_, expected",
    [
        ({"credit_max": 15}, (12, 15)),
        ({"credit_max": 10}, (10, 10)),  # below the old minimum
        ({"credit_min": 20}, (20, 20)),  # above the old maximum
        ({"credit_min": 9, "credit_max": 13}, (9, 13)),
    ],
)
def test_a_new_credit_limit_bends_the_other_end_if_it_must(solver, given_, expected):
    context = CONTEXT.model_copy(update={"request": f"credits: {list(given_.values())}"})
    output = solve_schedule(SolveScheduleInput(**given_), context)
    credit = output.interpretation.credit_range
    assert (credit.min, credit.max) == expected and not credit.is_default


def test_small_models_can_write_days_and_times_loosely():
    args = SolveScheduleInput(no_class_days=["Friday", "fri", "M"], no_class_before="09:00")
    assert args.no_class_days == ["Fri", "Fri", "Mon"] and args.no_class_before == time(9)


# --- apply_changes


def base(**hard):
    return Interpretation(
        hard=HardConstraints(**hard), credit_range=CreditRange(min=12, max=18, is_default=True)
    )


def test_a_new_limit_keeps_the_earlier_ones():
    before = base(no_days=["Fri"]).model_copy(update={"inclusions": ["CS 4820"]})
    after = apply_changes(
        before, ConstraintChanges(add_hard=HardConstraints(earliest_start=time(9)))
    )
    assert after.hard.no_days == ["Fri"] and after.hard.earliest_start == time(9)
    assert after.inclusions == ["CS 4820"] and after.credit_range.is_default
    assert before.hard.earliest_start is None  # the original is untouched


def test_a_limit_can_be_replaced_by_removing_it_first():
    before = base(earliest_start=time(10))
    add = HardConstraints(earliest_start=time(9))
    stricter = apply_changes(before, ConstraintChanges(add_hard=add))
    assert stricter.hard.earliest_start == time(10)
    relaxed = apply_changes(before, ConstraintChanges(remove=["earliest_start"], add_hard=add))
    assert relaxed.hard.earliest_start == time(9)


def test_pin_and_exclude_undo_each_other():
    pinned = apply_changes(base(), ConstraintChanges(pin=["CS 4320"]))
    excluded = apply_changes(pinned, ConstraintChanges(exclude=["CS 4320"]))
    assert excluded.inclusions == [] and excluded.exclusions == ["CS 4320"]
    again = apply_changes(excluded, ConstraintChanges(pin=["CS 4320"]))
    assert again.inclusions == ["CS 4320"] and again.exclusions == []


@given(strategies.interpretations, strategies.changes)
def test_a_refinement_never_drops_what_it_does_not_mention(before, changes):
    after = apply_changes(before, changes)
    if "no_days" not in changes.remove:
        assert set(before.hard.no_days) <= set(after.hard.no_days)
    if before.hard.earliest_start and "earliest_start" not in changes.remove:
        assert after.hard.earliest_start >= before.hard.earliest_start
    if before.hard.latest_end and "latest_end" not in changes.remove:
        assert after.hard.latest_end <= before.hard.latest_end
    assert set(before.hard.required_categories) <= set(after.hard.required_categories)
    assert set(before.inclusions) - set(changes.exclude) <= set(after.inclusions)
    assert set(before.exclusions) - set(changes.pin) <= set(after.exclusions)
    if changes.set_credit_range is None:
        assert after.credit_range == before.credit_range


@given(strategies.interpretations, strategies.changes)
def test_no_course_is_both_required_and_excluded(before, changes):
    after = apply_changes(before, changes)
    assert not set(after.inclusions) & set(after.exclusions)


@given(strategies.interpretations, strategies.changes)
def test_applying_a_change_twice_is_the_same_as_once(before, changes):
    once = apply_changes(before, changes)
    assert apply_changes(once, changes) == once


@given(strategies.interpretations, strategies.changes)
def test_the_original_interpretation_is_never_modified(before, changes):
    copy = before.model_copy(deep=True)
    apply_changes(before, changes)
    assert before == copy
