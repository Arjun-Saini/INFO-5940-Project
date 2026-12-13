"""Replies recorded from qwen3:8b on 2026-12-10, each of which broke a request."""

from __future__ import annotations

from datetime import time

import pytest

from app import service
from app.state import load_state
from app.tools.grounding import stated_days, stated_time
from tests.fakes import session
from tests.fakes.llm import call, say
from tests.fakes.session import SESSION


@pytest.fixture
def kept(storage):
    state = session.kept(hard={"no_days": ["Fri"], "earliest_start": "08:00"})
    storage.states[SESSION] = state.model_dump_json()


def test_prerequisites_are_answered_even_though_check_prereqs_is_not_built(model):
    model.route("ask_course_info", scope="catalog", courses=["CS 4780"])
    model.replies = [call("check_prereqs", course_id="CS 4780"), say("CS 2110 and MATH 1920.")]
    reply = service.handle_message(SESSION, "What are the prerequisites for CS 4780?").reply
    assert reply == "CS 2110 and MATH 1920."
    # the model had the facts before it called anything
    assert "CS 2110 or equivalent, and MATH 1920" in model.seen[1]["messages"][-1]["content"]


# Copied from "Current limits", which used to be shown to the model as JSON.
COPIED = {
    "no_class_before": "08:00",
    "no_class_after": "23:59",
    "soft": {"credit_target": None, "free_days": [], "low_workload": False},
    "hard": {"earliest_start": None, "latest_end": None, "no_days": []},
    "replace_sections": ["CS 4780-001"],
    "credit_range": {"max": 18, "min": 12},
    "lighter_workload": False,
    "no_class_days": [],
}


def test_promising_to_retry_is_not_an_answer(model, solver, kept):
    model.route("refine_schedule")
    model.replies = [
        call("solve_schedule", **COPIED),
        say("Let me try again with the correct parameters."),
        call("solve_schedule", replace_sections=["CS 4780-001"]),
        say("Done"),
    ]
    reply = service.handle_message(SESSION, "swap out the 8am").reply
    assert "moves CS 4780-001 LEC" in reply


def test_a_model_that_never_corrects_itself_still_stops(model, solver, kept):
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", **COPIED)] + [say("Let me try again.")] * 3
    reply = service.handle_message(SESSION, "swap out the 8am").reply
    assert "haven't changed" in reply and solver.calls == []


def test_limits_are_described_in_words_not_json(model, solver, kept):
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", replace_sections=["CS 4780-001"]), say("ok")]
    service.handle_message(SESSION, "swap out the 8am")
    prompt = model.seen[1]["messages"][1]["content"]
    assert "no class on Fri" in prompt and "{" not in prompt


def test_limits_nobody_asked_for_are_ignored(model, solver, kept, storage):
    model.route("refine_schedule")
    model.replies = [
        call(
            "solve_schedule", credit_max=12, credit_min=12, lighter_workload=True,
            replace_sections=["CS 4780-001"], no_class_before="09:30", no_class_after="23:59",
            no_class_days=["Mon"], remove_constraints=["no_days", "earliest_start"],
        ),
        say("Moved."),
    ]  # fmt: skip
    service.handle_message(SESSION, "swap out the 8am")
    _, changes, _ = solver.calls[0]
    assert changes.replace_sections == ["CS 4780-001"]
    assert changes.set_credit_range is None and changes.remove == []
    saved = load_state(SESSION).interpretation
    assert saved.hard.no_days == ["Fri"] and saved.hard.earliest_start == time(8)
    assert saved.hard.latest_end is None and not saved.soft.low_workload
    span = next(s for s in storage.traces[-1]["data"]["spans"] if s["name"] == "solve_schedule")
    assert "no_class_days" in span["attrs"]["ignored"]  # visible when diagnosing


@pytest.mark.parametrize(
    "message, arguments",
    [
        ("no classes before 9am", {"no_class_before": "09:00"}),
        ("keep it under 15 credits", {"credit_max": 15}),
        ("no Mondays", {"no_class_days": ["Mon"]}),
        ("something less heavy", {"lighter_workload": True}),
        ("Fridays are fine after all", {"remove_constraints": ["no_days"]}),
        ("earlier classes are ok", {"remove_constraints": ["earliest_start"]}),
        ("add CS 4320", {"add_courses": ["CS 4320"]}),
    ],
)
def test_limits_the_student_asked_for_are_kept(model, solver, kept, message, arguments):
    model.route("refine_schedule")
    model.replies = [call("solve_schedule", **arguments), say("Done.")]
    before = load_state(SESSION).interpretation
    assert service.handle_message(SESSION, message).schedules
    assert load_state(SESSION).interpretation != before


def test_empty_text_for_an_optional_argument_means_left_out(model, solver, kept):
    model.route("refine_schedule")
    model.replies = [
        call("solve_schedule", replace_sections=["CS 4780-001"], no_class_before=""),
        say("Moved."),
    ]
    assert service.handle_message(SESSION, "swap out the 8am").schedules


def test_a_plan_has_no_midnight_limits(model):
    model.route("plan_schedule")
    model.replies = [say("ok")]
    model.draft(no_class_before="00:00", no_class_after="23:59", include_courses=["CS 4820"])
    text = "I need 2 ML electives and no Friday classes, and I also want to take CS 4820."
    hard = service.handle_message(SESSION, text).interpretation.hard
    assert hard.earliest_start is None and hard.latest_end is None


@pytest.mark.parametrize(
    "value, text, kept_",
    [
        (time(9), "no classes before 9am", True),
        (time(17), "nothing after 5pm", True),
        (time(10, 30), "nothing before 10:30", True),
        (time(10), "no morning classes", True),
        (time(17), "no classes before 9am", False),  # 5 was never mentioned
        (time(8), "swap out the 8am", False),  # a class, not a limit
        (time(0), "nothing before 12am", False),  # no limit at all
        (time(8), "take CS 4820 and 2 electives", False),
    ],
)
def test_which_time_limits_count(value, text, kept_):
    assert (stated_time(value, text) is not None) is kept_


@pytest.mark.parametrize(
    "text, days",
    [
        ("no Fridays", ["Fri"]),
        ("tues and thurs free", ["Tue", "Thu"]),
        ("nothing on Wednesday or weekends", ["Wed", "Sat", "Sun"]),
        ("money to satisfy my monitor", []),
    ],
)
def test_which_days_count(text, days):
    everything = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "someday"]
    assert stated_days(everything, text) == days
