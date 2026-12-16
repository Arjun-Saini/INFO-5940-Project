"""Adding and removing courses in the kept schedule (FR-SEL-04, US-26, U3 BR-30 to BR-35)."""

from __future__ import annotations

from datetime import date

import pytest

from app import service
from app.errors import UserFacingError
from app.models.events import CandidateEvent, EventStatus
from app.models.planning import CreditRange
from app.state import load_state, save_state
from app.tools.schedule_edits import LAST_COURSE
from tests.fakes import session
from tests.fakes.materials import document
from tests.fakes.session import SESSION

# Enough for the kept CS 4780, CS 4740 and CS 4820 to have their prerequisites.
PASSED = ["CS 1110", "CS 2110", "CS 2800", "MATH 1920"]


def keep(credit_range=None, **interpretation):
    """Kept: CS 4780-001 Tue/Thu 8:05, CS 4740 Mon/Wed 1:25, CS 4820 Mon/Wed 10:10."""
    state = session.kept(**interpretation)
    if credit_range:
        state.interpretation = state.interpretation.model_copy(
            update={"credit_range": CreditRange(**credit_range)}
        )
    state.completed_courses = list(PASSED)
    save_state(state)
    return state


def kept():
    return load_state(SESSION).active_schedule


def test_a_course_that_fits_is_added_and_the_schedule_is_marked_edited():
    keep()
    edit = service.add_course(SESSION, "CS 4300")
    assert edit.refused is None
    schedule = kept()
    assert schedule.course_ids == ["CS 4780", "CS 4740", "CS 4820", "CS 4300"]
    assert schedule.edited and schedule.added == ["CS 4300"] and schedule.checked
    assert schedule.credits == 16 and "CS 4300" not in schedule.solver_chosen


def test_a_time_clash_is_refused_and_nothing_changes():  # SCH-01, BR-30
    keep()
    before = kept()
    edit = service.add_course(SESSION, "CS 4110")  # Mon/Wed/Fri 10:10, like CS 4820
    assert "same time" in edit.refused and "CS 4820" in edit.refused
    assert kept() == before
    assert "CS 4110" not in load_state(SESSION).interpretation.inclusions


def test_missing_prerequisites_are_allowed_with_a_warning():  # SCH-05
    keep()
    edit = service.add_course(SESSION, "CS 4786")  # needs MATH 2940
    assert edit.refused is None
    assert edit.schedule.warnings == ["The prerequisites of CS 4786 are not met"]
    assert not edit.schedule.checked


def test_a_completed_course_is_allowed_with_a_warning():  # SCH-09
    keep()
    edit = service.add_course(SESSION, "CS 2800")  # passed, and fits
    assert edit.refused is None and edit.schedule.warnings == ["CS 2800 is already completed"]
    edit = service.remove_course(SESSION, "CS 4740")  # still warned after a later edit
    assert edit.schedule.warnings == ["CS 2800 is already completed"]


def test_the_requests_own_rules_show_as_no_longer_met():  # SCH-03, SCH-04
    keep(hard={"no_days": ["Fri"]}, credit_range={"min": 12, "max": 14})
    edit = service.add_course(SESSION, "CS 4220")  # Fri 1:25, needs MATH 2940
    assert edit.refused is None
    assert "CS 4220-001 meets on a day with no class" in edit.schedule.no_longer_met
    assert "16 credits is outside 12 to 14" in edit.schedule.no_longer_met
    assert edit.schedule.warnings == ["The prerequisites of CS 4220 are not met"]


def test_the_solvers_own_rules_do_not_apply():  # SCH-10 to SCH-12, BR-30
    keep(credit_range={"min": 4, "max": 30})
    edit = service.add_course(SESSION, "CS 4300")
    assert edit.schedule.checked and not edit.schedule.no_longer_met


def test_an_edit_becomes_part_of_the_request():  # BR-35
    keep(exclusions=["CS 4300"])
    service.add_course(SESSION, "CS 4300")
    service.remove_course(SESSION, "CS 4740")
    asked = load_state(SESSION).interpretation
    assert "CS 4300" in asked.inclusions and "CS 4300" not in asked.exclusions
    assert "CS 4740" in asked.exclusions


def test_removing_a_named_course_is_not_reported_as_missing():  # BR-35, SCH-06
    keep(inclusions=["CS 4820"], credit_range={"min": 4, "max": 18})
    edit = service.remove_course(SESSION, "CS 4820")
    assert edit.refused is None and not edit.schedule.no_longer_met


def test_the_last_course_cannot_be_removed():  # BR-33
    state = session.kept("CS 4780-001")
    save_state(state)
    edit = service.remove_course(SESSION, "CS 4780")
    assert edit.refused == LAST_COURSE and kept().course_ids == ["CS 4780"]


def test_sections_can_be_switched_and_are_checked_again():  # BR-31
    keep()
    choices = service.course_groups(SESSION, "CS 4780")
    found = [[s.section_id for s in g.sections] for g in choices]
    assert found == [["CS 4780-001"], ["CS 4780-002"]]
    assert choices[1].clashes_with == []
    service.add_course(SESSION, "CS 4780", sections=["CS 4780-002"])
    schedule = kept()
    assert "CS 4780-002" in [s.section_id for s in schedule.sections]
    assert "CS 4780-001" not in [s.section_id for s in schedule.sections]
    assert schedule.added == []  # it was there already


def test_adding_picks_the_first_choice_that_fits():  # BR-31
    keep()
    service.remove_course(SESSION, "CS 4780")
    service.add_course(SESSION, "CS 4300")  # Tue/Thu 2:55
    service.add_course(SESSION, "CS 4780")  # 001 at 8:05 fits, so it is first
    assert "CS 4780-001" in [s.section_id for s in kept().sections]


def test_an_unknown_course_or_no_kept_schedule_is_explained():
    save_state(session.planned())
    with pytest.raises(UserFacingError, match="Keep a schedule first"):
        service.add_course(SESSION, "CS 4300")
    keep()
    with pytest.raises(UserFacingError):
        service.add_course(SESSION, "CS 9999")
    with pytest.raises(UserFacingError, match="isn't in your schedule"):
        service.remove_course(SESSION, "CS 4300")


def test_a_removed_courses_syllabi_and_deadlines_are_hidden_and_come_back(library, events):
    keep()  # DEC-51
    library.add("Prelim 1 is on Thursday, October 15.", meta=document(course_id="CS 4740"))
    events.add(
        CandidateEvent(
            event_id="doc-1-e1",
            document_id="doc-1",
            course_id="CS 4740",
            assignment="Prelim 1",
            original_wording="Thursday, October 15",
            interpreted=date(2026, 10, 15),
            all_day=True,
            source_chunk_id="doc-1-p5-1",
            status=EventStatus.CONFIRMED,
        )  # fmt: skip
    )
    assert [d.course_id for d in service.list_documents(SESSION)] == ["CS 4740"]
    service.remove_course(SESSION, "CS 4740")
    assert service.list_documents(SESSION) == []
    assert service.week_ahead(SESSION, date(2026, 10, 12)).items == []
    service.add_course(SESSION, "CS 4740")
    assert [d.course_id for d in service.list_documents(SESSION)] == ["CS 4740"]
    assert service.week_ahead(SESSION, date(2026, 10, 12)).items


def test_each_edit_is_traced_without_student_data(storage):
    keep()
    service.add_course(SESSION, "CS 4110")
    spans = [s for t in storage.traces for s in t["data"]["spans"] if s["name"] == "add_course"]
    span = spans[0]
    assert span["attrs"]["refused"] is True and span["attrs"]["course_id"] == "CS 4110"
