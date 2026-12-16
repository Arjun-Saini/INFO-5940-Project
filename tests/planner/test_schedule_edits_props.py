"""Properties of editing the kept schedule (course edits code plan, step 6; PBT-02, PBT-03)."""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.models.planning import CreditRange, Interpretation
from app.state import SessionState
from app.tools import checker, schedule_edits
from tests import strategies as own
from tests.fakes.catalog import all_courses
from tests.fakes.planning import canned

PASSED = ["CS 1110", "CS 2110", "CS 2800", "MATH 1920"]
FIXTURES = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


@given(st.one_of(own.schedule_edits, own.section_groups, own.edited_schedules()))
def test_every_new_model_survives_json(value):  # PBT-02
    assert type(value).model_validate_json(value.model_dump_json()) == value


@given(own.edited_states)
def test_a_session_with_an_edited_schedule_survives_json(state):  # PBT-02, NFR-TEST-05(f)
    assert SessionState.model_validate_json(state.model_dump_json()) == state


def _problem(completed):
    asked = Interpretation(credit_range=CreditRange(min=1, max=30))
    return schedule_edits.problem(asked, completed, [])


@FIXTURES
@given(
    st.sampled_from(canned()), own.catalog_courses, st.lists(st.sampled_from(PASSED), unique=True)
)
def test_an_add_never_saves_a_clash_and_a_refusal_changes_nothing(kept, course_id, completed):
    problem = _problem(completed)
    edit = schedule_edits.add(kept, all_courses()[course_id], None, problem)  # PBT-03, BR-30
    if edit.refused:
        assert edit.schedule == kept
        return
    found = checker.check(edit.schedule, problem).violations
    assert not [v for v in found if v.startswith(("SCH-01", "SCH-02"))]
    assert edit.schedule.edited and course_id in edit.schedule.course_ids
    total = sum(all_courses()[c].credits_min for c in edit.schedule.course_ids)
    assert edit.schedule.credits == total


@FIXTURES
@given(st.sampled_from(canned()), own.catalog_courses)
def test_adding_then_removing_a_new_course_gives_back_the_courses(kept, course_id):  # PBT-03
    problem = _problem(PASSED)
    if course_id in kept.course_ids:
        return
    added = schedule_edits.add(kept, all_courses()[course_id], None, problem)
    if added.refused:
        return
    back = schedule_edits.remove(added.schedule, course_id, problem)
    assert back.refused is None and back.schedule.course_ids == kept.course_ids
    assert back.schedule.added == []


@FIXTURES
@given(st.sampled_from(canned()), st.data())
def test_removing_never_leaves_no_course(kept, data):  # PBT-03, BR-33
    problem = _problem(PASSED)
    schedule = kept
    for _ in range(len(kept.course_ids) + 1):
        course_id = data.draw(st.sampled_from(schedule.course_ids))
        edit = schedule_edits.remove(schedule, course_id, problem)
        if edit.refused:
            assert edit.refused == schedule_edits.LAST_COURSE and len(schedule.course_ids) == 1
            break
        schedule = edit.schedule
        assert schedule.course_ids
