"""Both U3 suites and the runner, with a scripted model.

The session-memory test scripts an ideal model for every conversation, development and final, and
expects every step to match: if one does not, the case's expectation is wrong, not the model. This
is how the drafted cases are checked against the real router, planner, solver and checker.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.models.courses import find_course_ids
from eval import run as runner
from eval.harness import core
from eval.harness.core import EvalConfig, SuiteResult
from eval.suites import routing, session_memory
from tests.fakes.llm import call, say

# --- Routing


def test_the_routing_suite_scores_intents_scopes_questions_and_the_threshold(model):
    script = {  # dev case id -> (intent the model returns, confidence)
        "dev-p1": ("plan_schedule", 0.9), "dev-p2": ("plan_schedule", 0.9),
        "dev-r1": ("refine_schedule", 0.9), "dev-r2": ("refine_schedule", 0.9),
        "dev-c1": ("ask_course_info", 0.4),  # right, but unsure: the router asks
        "dev-m1": ("ask_course_info", 0.9), "dev-d1": ("ask_deadline", 0.9),
        "dev-e1": ("export_calendar", 0.9), "dev-o1": ("out_of_scope", 0.9),
        "dev-o2": ("plan_schedule", 0.3),  # wrong, and unsure
    }  # fmt: skip
    for case in core.load_cases("routing", EvalConfig()):
        intent, confidence = script[case["id"]]
        scope = case.get("scope") or "none"
        model.route(intent, scope=scope, confidence=confidence,
                    courses=find_course_ids(case["message"]))  # fmt: skip
    result = routing.run(EvalConfig())
    metrics = result.metrics()
    assert metrics["intent accuracy"] == "9/10 (90.0%)"
    assert metrics["scope accuracy (ask_course_info)"] == "2/2 (100.0%)"
    assert metrics["clarifying question asked when expected"] == "1/1 (100.0%)"  # "the 9am"
    assert metrics["no clarifying question when none expected"] == "7/9 (77.8%)"  # c1, o2
    assert result.extra["confusion (expected -> got)"]["out_of_scope -> plan_schedule"] == 1
    assert result.extra["threshold"] == {
        "value": 0.6, "below threshold": 2, "right intent anyway": 1,
    }  # fmt: skip
    assert {f["id"] for f in result.failures} == {"dev-c1", "dev-o2"}
    assert result.cases == 10 and result.unreviewed == 10


# --- Session memory: an ideal model for every drafted conversation

JORDAN_PLAN = {"no_class_days": ["Fri"], "topics": [{"phrase": "ML electives", "tag": "ml",
               "count": 2}], "include_courses": ["CS 3700"]}  # fmt: skip


def plan(**draft: Any) -> tuple[list[Any], list[Any]]:
    return [("route", "plan_schedule", (), "none"), ("draft", draft)], [say("ok")]


def refine(**arguments: Any) -> tuple[list[Any], list[Any]]:
    return [("route", "refine_schedule", (), "none")], [call("solve_schedule", **arguments),
                                                        say("Done.")]  # fmt: skip


def ask(intent: str, scope: str, text: str, replies: list[Any]) -> tuple[list[Any], list[Any]]:
    return [("route", intent, tuple(find_course_ids(text)), scope)], replies


def catalog(text: str) -> tuple[list[Any], list[Any]]:
    return ask("ask_course_info", "catalog", text, [say("From the catalog: ...")])


def materials(text: str, intent: str = "ask_course_info") -> tuple[list[Any], list[Any]]:
    return ask(intent, "materials", text, [call("search_materials", queries=[text]),
                                           say("I couldn't find that.")])  # fmt: skip


def off_topic() -> tuple[list[Any], list[Any]]:
    return [("route", "out_of_scope", (), "none")], []


NONE: tuple[list[Any], list[Any]] = ([], [])

FILLER_ROUTE = {"ask_course_info": catalog, "out_of_scope": lambda text: off_topic()}

SCRIPTS: dict[str, list[tuple[list[Any], list[Any]]]] = {
    "dev-plan-keep-ask": [
        NONE,
        plan(
            no_class_days=["Fri"],
            include_courses=["CS 3700"],
            topics=[{"phrase": "ML course", "tag": "ml", "count": 1}],
        ),  # fmt: skip
        NONE,
        NONE,
        materials("What's the late policy for CS 3700?"),
    ],
    "dev-refine": [NONE, plan(**JORDAN_PLAN), NONE, refine(no_class_before="13:00")],
    "demo-handoff": [
        NONE,
        plan(**JORDAN_PLAN),
        NONE,
        NONE,
        materials("What's the late policy for CS 3780?"),
        materials("When is CS 3780 Homework 3 due?", intent="ask_deadline"),
        catalog("What are the prerequisites for CS 4787?"),
    ],
    "refine-keeps-limits": [
        NONE,
        plan(**JORDAN_PLAN),
        NONE,
        refine(no_class_after="19:00"),
        refine(credit_max=14),  # nothing fits, so nothing changes
        refine(prefer_free_days=["Mon"]),
    ],
    "pin-exclude-clarify": [
        NONE,
        plan(**JORDAN_PLAN),
        NONE,
        NONE,
        NONE,
        ([("route", "refine_schedule", (), "none")], []),  # the router asks: no 8am class
        off_topic(),
    ],
    "topic-switch-and-add": [
        NONE,
        plan(no_class_days=["Fri"], include_courses=["CS 3700", "CS 3780"]),
        catalog("What are the prerequisites for CS 4789?"),
        NONE,
        plan(include_courses=["CS 4744"]),
        NONE,
        NONE,
        materials("What's the late policy for CS 4744?"),
    ],
}


def _long_script() -> list[tuple[list[Any], list[Any]]]:
    raw = next(
        c for c in core.load_cases("session_memory", EvalConfig(final=True))
        if c["id"] == "long-conversation"
    )  # fmt: skip
    steps: list[tuple[list[Any], list[Any]]] = [NONE, plan(**JORDAN_PLAN), NONE, NONE]
    for step in raw["steps"][4:-1]:
        steps.append(FILLER_ROUTE[step["expect"]["intent"]](step["text"]))
    steps[-1] = (steps[-1][0], [*steps[-1][1], say("The student planned CS 3700 and two ML "
                                                   "electives and kept schedule A.")])  # fmt: skip
    steps.append(materials("When is CS 3780 Homework 3 due?", intent="ask_deadline"))
    return steps


@pytest.fixture
def scripted(model, monkeypatch):
    """Before each step, queue that step's model replies; afterwards, check none were left."""
    scripts = {**SCRIPTS, "long-conversation": _long_script()}
    position: dict[str, int] = {}
    leftovers: list[str] = []
    real_do = session_memory._do

    def do(step, session_id):
        name = session_id.removeprefix("eval-memory-")
        index = position.get(name, 0)
        position[name] = index + 1
        structured, replies = scripts[name][index]
        model.structured.clear()
        model.replies = list(replies)
        for item in structured:
            if item[0] == "route":
                _, intent, courses, scope = item
                model.route(intent, scope=scope, courses=courses)
            else:
                model.draft(**item[1])
        outcome = real_do(step, session_id)
        if model.structured or model.replies:
            leftovers.append(f"{name} step {index + 1}")
        return outcome

    monkeypatch.setattr(session_memory, "_do", do)
    return leftovers


@pytest.mark.parametrize("final", [False, True])
def test_every_drafted_conversation_holds_with_an_ideal_model(scripted, final):
    result = session_memory.run(EvalConfig(final=final))
    assert result.failures == [], json.dumps(result.failures, indent=1)
    steps = result.totals["steps whose state matched"]
    assert result.metrics()["steps whose state matched"] == f"{steps}/{steps} (100.0%)"
    assert scripted == []  # every scripted reply was used: the steps called the model as expected


def test_a_wrong_answer_is_reported_with_what_was_expected(model, monkeypatch):
    model.route("out_of_scope")  # the demo request misread
    from eval.harness.core import load_cases

    conversation = load_cases("session_memory", EvalConfig())[1]  # dev-refine
    monkeypatch.setattr(
        session_memory, "load_cases",
        lambda suite, config: [{**conversation, "steps": conversation["steps"][:2]}],
    )  # fmt: skip
    result = session_memory.run(EvalConfig())
    assert result.metrics()["steps whose state matched"] == "1/2 (50.0%)"
    (failure,) = result.failures
    assert failure["id"] == "dev-refine step 2"
    assert failure["wrong"]["intent"] == {"expected": "plan_schedule", "got": "out_of_scope"}


# --- Report and runner


def test_the_report_has_counts_percentages_and_the_configuration(tmp_path):
    result = SuiteResult("routing", cases=2, unreviewed=2, latencies_ms=[10, 30, 20], tokens=7)
    result.count("intent accuracy", True)
    result.count("intent accuracy", False)
    path = core.write_report([result], EvalConfig(), tmp_path)
    text = path.read_text()
    assert "| intent accuracy | 1/2 (50.0%) |" in text and "2 not yet reviewed" in text
    data = json.loads(path.with_suffix(".json").read_text())
    configuration = data["configuration"]
    assert configuration["estimated_cost_usd"] == 0.0  # FR-EVAL-03
    assert {"agent_model", "router_model", "num_ctx", "today_override"} <= set(configuration)
    assert configuration["router_confidence_threshold"] == 0.6
    assert data["suites"][0]["latency"] == {"median_ms": 20, "p95_ms": 30}


def test_the_command_runs_a_suite_and_writes_a_report(model, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(runner, "write_report", lambda r, c: core.write_report(r, c, tmp_path))
    for case in core.load_cases("routing", EvalConfig()):
        model.route(case["intent"] or "out_of_scope", scope=case.get("scope") or "none",
                    courses=find_course_ids(case["message"]))  # fmt: skip
    assert runner.main(["--suite", "routing", "--limit", "3"]) == 0
    out = capsys.readouterr().out
    assert "intent accuracy: 3/3 (100.0%)" in out
    assert list(tmp_path.glob("*.md")) and list(tmp_path.glob("*.json"))


def test_suites_are_discovered_by_module():
    assert {"routing", "session_memory"} <= set(runner.available())


@pytest.mark.parametrize(
    "key, expected, got, holds",
    [
        ("schedules_exclude", "CS 1710", [["CS 1710", "CS 3700"], ["CS 3700"]], False),
        ("schedules_exclude", "CS 1710", [["CS 3700"]], True),
        ("schedules_include", "CS 3700", [["CS 3700"], ["CS 3780"]], False),
        ("schedules_include", "CS 3700", [], False),  # no schedules at all
        ("inclusions_include", ["CS 3700", "CS 2024"], ["CS 3700"], False),
        ("active", ["CS 3780", "CS 3700"], ["CS 3700", "CS 3780"], True),
        ("active", None, None, True),
        ("active_includes", "CS 4744", None, False),
        ("turns_at_most", 6, 7, False),
        ("credit_range", [12, 14], [12.0, 14.0], True),
        ("credit_range", [12, 14], None, False),
        ("reply_contains", "No other   section", "no other section of CS 3780 fits", True),
        ("no_days", ["Fri"], ["Fri", "Mon"], False),
    ],
)
def test_each_expectation_is_checked(key, expected, got, holds):
    assert session_memory._holds(key, expected, got) is holds


def test_an_unknown_expectation_is_refused():
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="unknown expectations"):
        session_memory.Step(do="say", text="hi", expect={"intnet": "plan_schedule"})


def test_without_ollama_the_command_says_so(monkeypatch, capsys):
    from app import llm
    from app.errors import LLMUnavailableError

    def down(*args, **kwargs):
        raise LLMUnavailableError("The local model isn't responding.")

    monkeypatch.setattr(llm, "chat_structured", down)
    assert runner.main(["--suite", "routing", "--limit", "1"]) == 1
    assert "Stopped: The local model isn't responding." in capsys.readouterr().out
