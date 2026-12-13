"""Whole requests through app.service, as the UI makes them."""

from __future__ import annotations

import pytest

from app import service
from app.errors import LLMUnavailableError, UserFacingError
from app.models.planning import ConstraintChanges, CreditRange, Interpretation, SolveResult
from app.state import load_state
from app.tools import planning
from tests.fakes.llm import call, say
from tests.fakes.planning import schedule, unavailable
from tests.fakes.session import SESSION

DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 4820."


def plan(model):
    model.route("plan_schedule")
    model.replies = [say("ok")]
    model.draft(
        no_class_days=["Fri"],
        topics=[{"phrase": "ML electives", "tag": "ml", "count": 2}],
        include_courses=["CS 4820"],
    )
    return service.handle_message(SESSION, DEMO)


def solve(model, interpretation):
    model.replies = [say("Three options.")]
    return service.solve_confirmed(SESSION, interpretation)


def planned_and_kept(model):
    solve(model, plan(model).interpretation)
    return service.keep_schedule(SESSION, "A")


def test_plan_solve_keep_then_ask(model, solver):
    """README: the handoff from the planner to the materials agent."""
    response = plan(model)
    assert response.intent == "plan_schedule" and response.interpretation.inclusions == ["CS 4820"]

    solved = solve(model, response.interpretation)
    assert [s.label for s in solved.result.schedules] == ["A", "B", "C"]

    snapshot = service.keep_schedule(SESSION, "A")
    assert snapshot.active_schedule.course_ids == ["CS 4780", "CS 4740", "CS 4820"]

    model.route("ask_course_info", scope="materials", courses=["CS 4780"])
    model.replies = [call("search_materials", queries=["late policy"]), say("...")]
    answer = service.handle_message(SESSION, "What's the late policy for CS 4780?")
    assert answer.intent == "ask_course_info"
    assert "isn't available yet" in answer.reply  # until U4 fills the contract
    assert "CS 4780, CS 4740, CS 4820" in model.seen[-1]["messages"][-3]["content"]


def test_refining_after_keeping(model, solver):
    planned_and_kept(model)
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", replace_sections=["CS 4780-001"]), say("Swapped.")]
    response = service.handle_message(SESSION, "swap out the 8am")
    assert response.reply == "Swapped."
    assert response.schedules[0].sections[0].section_id == "CS 4780-002"
    state = load_state(SESSION)
    assert state.candidates == response.schedules
    assert state.interpretation.hard.no_days == ["Fri"]


def test_a_failed_change_leaves_everything_as_it_was(model, solver):
    planned_and_kept(model)
    before = load_state(SESSION)
    solver.result = SolveResult(kind="infeasible", conflicts=["nothing fits"])
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", no_class_days=["Mon"]), say("Done!")]
    response = service.handle_message(SESSION, "no Mondays either")
    after = load_state(SESSION)
    assert "nothing fits" in response.reply and response.schedules == []
    assert after.interpretation == before.interpretation
    assert after.candidates == before.candidates


def test_a_clarifying_question_and_its_answer(model, solver, storage):
    planned_and_kept(model)
    state = load_state(SESSION)
    state.active_schedule = schedule("A", "CS 4780-001", "CS 2800-001")
    storage.states[SESSION] = state.model_dump_json()

    model.route("refine_schedule")
    question = service.handle_message(SESSION, "swap out the 8am")
    assert question.clarifying_question and "CS 2800-001" in question.reply

    model.replies = [call("solve_schedule", replace_sections=["CS 4780-001"]), say("Swapped.")]
    answer = service.handle_message(SESSION, "the first one")
    assert answer.reply == "Swapped."
    assert load_state(SESSION).pending is None


def test_moving_on_drops_the_question(model, solver, storage):
    planned_and_kept(model)
    state = load_state(SESSION)
    state.active_schedule = schedule("A", "CS 4780-001", "CS 2800-001")
    storage.states[SESSION] = state.model_dump_json()
    model.route("refine_schedule")
    service.handle_message(SESSION, "swap out the 8am")
    model.route("out_of_scope")
    service.handle_message(SESSION, "what's the weather?")
    assert load_state(SESSION).pending is None


def test_a_topic_switch_changes_agent(model, solver, storage):
    planned_and_kept(model)
    model.route("ask_course_info", scope="catalog", courses=["CS 4320"])
    model.replies = [call("search_courses", query="CS 4320"), say("SQL and more.")]
    assert service.handle_message(SESSION, "what is CS 4320 about?").reply == "SQL and more."
    model.route("out_of_scope")
    assert service.handle_message(SESSION, "weather?").reply == service.OUT_OF_SCOPE
    agents = [t["agent"] for t in storage.traces if t["data"]["action"] == "handle_message"]
    assert agents == ["planner", "planner", None]


def test_the_turn_is_remembered(model, storage):
    plan(model)
    state = load_state(SESSION)
    assert state.turns[-1].user == DEMO
    assert [role for _, role, _ in storage.messages] == ["user", "assistant"]


def test_the_current_assignment_is_remembered(model, solver):
    planned_and_kept(model)
    model.route("ask_deadline", courses=["CS 4780"])
    model.replies = [call("search_materials", queries=["hw3"]), say("x")]
    service.handle_message(SESSION, "when is CS 4780 hw3 due?")
    state = load_state(SESSION)
    assert (state.current_course, state.current_assignment) == ("CS 4780", "Homework 3")


# --- Errors


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
def test_bad_messages_never_reach_the_model(model, text):
    assert service.handle_message(SESSION, text).error and model.seen == []


def test_a_bad_session_id_is_refused(model):
    assert service.handle_message("../../etc", "hi").error
    with pytest.raises(UserFacingError):
        service.keep_schedule("a b", "A")


def test_a_missing_model_tells_the_student_what_to_do(model, storage):
    model.structured = [LLMUnavailableError("Check that Ollama is running.")]
    response = service.handle_message(SESSION, "hi")
    assert response.error and "Ollama" in response.reply
    assert storage.traces[0]["has_error"] and storage.states == {}


def test_a_crash_shows_nothing_internal(model, storage):
    model.structured = [RuntimeError("password=hunter2")]
    response = service.handle_message(SESSION, "hi")
    assert "hunter2" not in response.reply and response.trace_id[:8] in response.reply


# --- Buttons


def test_completed_courses(model):  # US-01
    snapshot = service.set_completed_courses(
        SESSION, ["cs 2110", "CS 2110", "MATH 1920"], [" Java OOP, equivalent to CS 2110 "]
    )
    assert snapshot.completed_courses == ["CS 2110", "MATH 1920"]
    assert snapshot.reported_equivalents == ["Java OOP, equivalent to CS 2110"]
    assert service.get_session(SESSION) == snapshot


@pytest.mark.parametrize(
    "completed, equivalents", [(["not a course"], []), ([], ["x" * 201]), ([], ["x"] * 31)]
)
def test_bad_completed_courses_change_nothing(storage, completed, equivalents):
    with pytest.raises(UserFacingError):
        service.set_completed_courses(SESSION, completed, equivalents)
    assert storage.states == {}


def interpretation(**fields):
    return Interpretation(credit_range=CreditRange(min=12, max=18), **fields)


def test_without_a_solver_the_button_says_so(monkeypatch):
    monkeypatch.setattr(planning, "solve_with_checks", unavailable)
    with pytest.raises(UserFacingError, match="isn't available yet"):
        service.solve_confirmed(SESSION, interpretation())


def test_an_edited_interpretation_is_checked(solver):
    with pytest.raises(UserFacingError, match="CS 9999"):
        service.solve_confirmed(SESSION, interpretation(inclusions=["CS 9999"]))
    assert solver.calls == []


def test_pinning_and_excluding(model, solver):
    solve(model, plan(model).interpretation)
    model.replies = [say("ok")]
    service.apply_changes(SESSION, ConstraintChanges(pin=["CS 4320"], exclude=["CS 4782"]))
    saved = load_state(SESSION).interpretation
    assert saved.inclusions == ["CS 4820", "CS 4320"] and saved.exclusions == ["CS 4782"]
    assert saved.hard.no_days == ["Fri"]


def test_changing_before_planning_is_refused():
    with pytest.raises(UserFacingError, match="Describe the schedule"):
        service.apply_changes(SESSION, ConstraintChanges(pin=["CS 4320"]))


def test_keeping_a_schedule_that_is_gone():
    with pytest.raises(UserFacingError, match="Find schedules again"):
        service.keep_schedule(SESSION, "A")


def test_sessions_do_not_share_anything(model, solver):  # US-09
    planned_and_kept(model)
    assert service.get_session("someone-else").active_schedule is None
