"""Intent identification (FR-RTE, FR-REF-03)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.errors import LLMUnavailableError, StructuredOutputError
from app.models.courses import find_course_ids, normalize_course_id
from app.router import (
    GENERIC_QUESTION,
    find_assignments,
    find_time_reference,
    resolve_pending,
    route_message,
)
from app.tracing import Trace
from tests import strategies
from tests.fakes import session
from tests.fakes.llm import FakeLLM


def ask(text, state, trace):
    return route_message(text, state, trace=trace)


# --- Reading the message


@pytest.mark.parametrize(
    "text, expected",
    [
        ("swap out the 8am", (8, None, "a", None)),
        ("Move my 8 AM lecture", (8, None, "a", None)),
        ("drop my 8:05", (8, 5, None, None)),
        ("the 10:10am one", (10, 10, "a", None)),
        ("the 8 o'clock", (8, None, None, None)),
        ("the 8 a.m. class", (8, None, "a", None)),
        ("change my Tuesday 1:25pm", (1, 25, "p", "Tue")),
        ("my 12pm", (12, None, "p", None)),
        # constraints and plain numbers are not references
        ("no classes before 9am", None),
        ("nothing after 5pm please", None),
        ("the 2 ML electives", None),
        ("the 2 algorithms courses", None),
        ("my 15 credits", None),
        ("the 4780 class", None),
        ("that 8 and the other", None),
    ],
)
def test_time_references(text, expected):
    found = find_time_reference(text)
    actual = (found.hour, found.minute, found.half, found.day) if found else None
    assert actual == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("cs4780 and CS 4820", ["CS 4780", "CS 4820"]),
        ("Cs-2110, MATH 1920", ["CS 2110", "MATH 1920"]),
        ("next fall 2026 or in 2027", []),
        ("CS 4780 and CS 4780", ["CS 4780"]),
    ],
)
def test_course_codes(text, expected):
    assert find_course_ids(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("hw3 and Homework 3", ["Homework 3"]),
        ("P2 is due before prelim 1", ["Project 2", "Prelim 1"]),
        ("see p. 3", []),
        ("pset #4", ["Problem Set 4"]),
    ],
)
def test_assignments(text, expected):
    assert find_assignments(text) == expected


@given(st.from_regex(r"[A-Za-z]{2,6}[ -]?[0-9]{4}", fullmatch=True))
def test_normalizing_a_course_code_twice_changes_nothing(code):
    once = normalize_course_id(code)
    assert normalize_course_id(once) == once


# --- Classification


@pytest.mark.parametrize(
    "intent",
    ["plan_schedule", "ask_course_info", "ask_deadline", "export_calendar", "out_of_scope"],
)
def test_a_confident_intent_is_used_as_is(model, trace, intent):
    model.route(intent)
    decision = ask("anything", session.new(), trace)
    assert decision.intent == intent and decision.clarifying_question is None


def test_the_router_uses_the_small_model_and_the_last_three_turns(model, trace):
    state = session.new()
    for number in range(5):
        state.append_turn(f"question {number}", "answer")
    model.route("out_of_scope")
    ask("hello", state, trace)
    prompt = model.seen[0]["messages"][-1]["content"]
    assert model.seen[0]["model"] == "llama3.2:3b"
    assert "question 1" not in prompt and "question 2" in prompt and "question 4" in prompt


def test_refining_without_a_schedule_is_planning(model, trace):
    model.route("refine_schedule")
    assert ask("no class before 9am", session.new(), trace).intent == "plan_schedule"


def test_pointing_at_a_class_with_a_schedule_is_refining(model, trace):
    model.route("plan_schedule")
    decision = ask("get rid of the 8am", session.kept(), trace)
    assert decision.intent == "refine_schedule"


def test_catalog_and_document_questions_are_told_apart(model, trace):
    model.route("ask_course_info", scope="catalog")
    assert ask("prereqs for CS 4780?", session.new(), trace).details.scope == "catalog"
    model.route("ask_course_info", scope="none")
    assert ask("late policy?", session.new(), trace).details.scope == "materials"


def test_invented_course_codes_are_dropped(model, trace):
    model.route("ask_course_info", courses=["CS 9999", "CS 4820"])
    assert ask("is it hard?", session.kept(), trace).details.course_ids == ["CS 4820"]


def test_courses_named_in_the_message_win(model, trace):
    model.route("ask_course_info", courses=["CS 4820"])
    assert ask("is cs 2110 hard?", session.kept(), trace).details.course_ids == ["CS 2110"]


def test_the_decision_is_traced(model, trace):
    model.route("ask_deadline", confidence=0.8)
    ask("when is hw3 due?", session.new(), trace)
    span = next(s for s in trace.spans if s.name == "route_message")
    assert span.attrs["intent"] == "ask_deadline" and span.attrs["confidence"] == 0.8


@given(
    st.text(max_size=80),
    st.lists(strategies.course_ids | st.just("CS 9999"), max_size=4),
    strategies.states,
)
def test_routed_courses_always_come_from_the_conversation(text, invented, state):
    state.pending = None
    fake = FakeLLM()
    fake.route("ask_course_info", courses=invented)
    with pytest.MonkeyPatch.context() as patch:
        fake.install(patch)
        decision = route_message(text, state, trace=Trace(session_id="s", action="t"))
    turns = " ".join(f"{t.user} {t.assistant}" for t in state.turns)
    schedules = [*state.candidates, *([state.active_schedule] if state.active_schedule else [])]
    seen = {c for s in schedules for c in s.course_ids}
    seen |= {state.current_course, *find_course_ids(f"{text}\n{turns}")}
    assert set(decision.details.course_ids) <= seen


# --- Clarifying questions


def test_low_confidence_asks_the_models_question(model, trace):
    model.route("ask_deadline", confidence=0.4, question="Which course do you mean?")
    decision = ask("hmm", session.new(), trace)
    assert decision.clarifying_question == "Which course do you mean?"


def test_low_confidence_without_a_usable_question_asks_the_generic_one(model, trace):
    model.route("ask_deadline", confidence=0.4, question="unclear")
    assert ask("hmm", session.new(), trace).clarifying_question == GENERIC_QUESTION


def test_a_confident_decision_ignores_the_models_question(model, trace):
    model.route("ask_deadline", confidence=0.9, question="Are you sure?")
    assert ask("when is hw3 due?", session.new(), trace).clarifying_question is None


def test_the_threshold_is_a_setting(model, trace, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("ROUTER_CONFIDENCE_THRESHOLD", "0.2")
    get_settings.cache_clear()
    model.route("ask_deadline", confidence=0.4)
    assert ask("when is hw3 due?", session.new(), trace).clarifying_question is None


def test_confidence_given_as_a_percentage_is_understood(model, trace):
    model.route("ask_deadline", confidence=95)
    assert ask("when is hw3 due?", session.new(), trace).confidence == 0.95


def test_unreadable_router_output_asks_instead_of_guessing(model, trace):
    model.structured = [StructuredOutputError("RouterOutput")]
    assert ask("hello", session.new(), trace).clarifying_question == GENERIC_QUESTION


def test_a_missing_model_is_not_hidden(model, trace):
    model.structured = [LLMUnavailableError("no ollama")]
    with pytest.raises(LLMUnavailableError):
        ask("hello", session.new(), trace)


def test_one_matching_class_is_resolved(model, trace):
    model.route("refine_schedule")
    decision = ask("swap out the 8am", session.kept(), trace)
    assert decision.details.section_ids == ["CS 4780-001"]
    assert decision.clarifying_question is None


TWO_8AMS = ("CS 4780-001", "CS 2800-001", "CS 4820-001")


def test_two_matching_classes_ask_which_even_when_the_intent_is_clear(model, trace):
    model.route("refine_schedule", confidence=1.0)
    decision = ask("swap out the 8am", session.kept(*TWO_8AMS), trace)
    assert "CS 4780-001" in decision.clarifying_question
    assert "CS 2800-001" in decision.clarifying_question
    assert len(decision.pending.options) == 2


def test_naming_the_course_settles_it(model, trace):
    model.route("refine_schedule")
    decision = ask("swap out the 8am CS 2800", session.kept(*TWO_8AMS), trace)
    assert decision.details.section_ids == ["CS 2800-001"]


def test_no_matching_class_says_so(model, trace):
    model.route("refine_schedule")
    question = ask("swap out my 6pm", session.kept(), trace).clarifying_question
    assert "6pm" in question


def test_with_no_schedule_kept_every_proposal_is_considered(model, trace):
    model.route("refine_schedule")
    decision = ask("swap out the 8am", session.planned(), trace)
    assert decision.details.section_ids == ["CS 4780-001"]


def test_a_time_limit_is_not_mistaken_for_a_class(model, trace):
    model.route("refine_schedule")
    decision = ask("no classes before 8am", session.kept(*TWO_8AMS), trace)
    assert decision.clarifying_question is None


def talked_about(*names):
    state = session.kept()
    for name in names:
        state.append_turn(f"tell me about {name}", "Sure.")
    return state


def test_it_refers_to_the_only_assignment_mentioned(model, trace):
    model.route("ask_deadline")
    decision = ask("when is it due?", talked_about("homework 3"), trace)
    assert decision.details.assignment == "Homework 3"


def test_it_is_ambiguous_after_two_assignments(model, trace):
    model.route("ask_deadline")
    decision = ask("when is it due?", talked_about("hw3", "hw4"), trace)
    assert "Homework 3" in decision.clarifying_question
    assert "Homework 4" in decision.clarifying_question


# --- Answering a clarifying question


def waiting(model, trace, text="swap out the 8am"):
    state = session.kept(*TWO_8AMS)
    model.route("refine_schedule")
    state.pending = ask(text, state, trace).pending
    return state


@pytest.mark.parametrize(
    "answer, section",
    [
        ("the first one", "CS 4780-001"),
        ("2", "CS 2800-001"),
        ("CS 2800", "CS 2800-001"),
        ("the 4780 one please", "CS 4780-001"),
    ],
)
def test_a_short_answer_resumes_the_request_without_the_model(model, trace, answer, section):
    state = waiting(model, trace)
    before = len(model.seen)
    decision = ask(answer, state, trace)
    assert decision.intent == "refine_schedule"
    assert decision.details.section_ids == [section]
    assert "swap out the 8am" in decision.message and section in decision.message
    assert len(model.seen) == before


@pytest.mark.parametrize(
    "text",
    [
        "what's the late policy for CS 4780?",
        "actually never mind, what is due this week",
        "either",
        "7",
        "the lecture",  # both are lectures
    ],
)
def test_anything_else_is_routed_normally(model, trace, text):
    state = waiting(model, trace)
    assert resolve_pending(text, state.pending) is None
