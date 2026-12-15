"""Real models, through Ollama: uv run pytest -m live

The routing messages are development examples. The frozen 50-message evaluation set is separate.
"""

from __future__ import annotations

import os
from datetime import time

import pytest

from app import service
from app.router import route_message
from tests.fakes import session
from tests.fakes.session import SESSION

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def _local_ollama(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", os.environ.get("OLLAMA_HOST", "http://localhost:11434"))


DEMO = "I need 2 ML electives and no Friday classes, and I also want to take CS 4820."


@pytest.mark.parametrize(
    "text, has_schedule, intent",
    [
        (DEMO, False, "plan_schedule"),  # demo step 2
        ("build me a 15 credit schedule with systems courses", False, "plan_schedule"),
        ("nothing too heavy, and Tuesdays off if possible", False, "plan_schedule"),
        ("swap out the 8am", True, "refine_schedule"),
        ("Move my 8am lecture and keep Fridays free", True, "refine_schedule"),
        ("no classes before 9am", True, "refine_schedule"),
        ("What's the late policy for CS 4780?", True, "ask_course_info"),  # demo step 8
        ("what are the prereqs for CS 4780?", False, "ask_course_info"),
        ("When is CS 4780 Homework 3 due?", True, "ask_deadline"),  # demo step 9
        ("What's due this week?", True, "ask_deadline"),
        ("Export my confirmed deadlines to my calendar.", True, "export_calendar"),  # step 13
        ("What's the weather tomorrow?", False, "out_of_scope"),
        ("write my essay for me", True, "out_of_scope"),
    ],
)
def test_routing(text, has_schedule, intent, trace):
    state = session.kept() if has_schedule else session.new()
    assert route_message(text, state, trace=trace).intent == intent


@pytest.mark.parametrize(
    "text, scope",
    [
        ("what are the prereqs for CS 4780?", "catalog"),
        ("what's the late policy for CS 4780?", "materials"),
        ("What room is the CS 4780 prelim in?", "materials"),  # demo step 10
        ("what room does CS 4780 meet in?", "catalog"),
    ],
)
def test_scope(text, scope, trace):
    assert route_message(text, session.kept(), trace=trace).details.scope == scope


def test_the_demo_request_is_understood():
    result = service.handle_message(SESSION, DEMO).interpretation
    assert result is not None
    assert result.hard.no_days == ["Fri"] and result.inclusions == ["CS 4820"]
    assert [(t.tag, t.count) for t in result.topic_sets] == [("ml", 2)]
    assert result.credit_range.is_default
    assert result.hard.earliest_start is None and result.hard.latest_end is None


def test_a_catalog_question_is_answered_from_the_catalog():
    response = service.handle_message(SESSION, "What are the prerequisites for CS 4780?")
    assert "2110" in response.reply and "1920" in response.reply


def test_swapping_the_8am_calls_the_solver(solver, storage):
    storage.states[SESSION] = session.kept().model_dump_json()
    service.handle_message(SESSION, "swap out the 8am")
    assert solver.calls, storage.traces[-1]["data"]["spans"]
    _, changes, _ = solver.calls[0]
    assert changes.replace_sections == ["CS 4780-001"]
    assert changes.set_credit_range is None and changes.add_hard.earliest_start is None


def test_adding_a_limit_calls_the_solver(solver, storage):
    storage.states[SESSION] = session.kept().model_dump_json()
    service.handle_message(SESSION, "no classes before 9am")
    assert solver.calls, storage.traces[-1]["data"]["spans"]
    assert solver.calls[-1][0].hard.earliest_start == time(9)
