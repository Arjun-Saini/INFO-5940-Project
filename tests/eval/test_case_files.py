"""The evaluation cases are valid, labeled with real intents and FA26 courses, and the frozen final
cases are separate from the development examples (FR-EVAL-01, 05; requirements section 7)."""

from __future__ import annotations

import json

import pytest

from app.models.courses import find_course_ids
from eval.harness.core import EvalConfig, load_cases
from eval.harness.stores import INTENTS
from eval.suites.routing import RoutingCase
from eval.suites.session_memory import Conversation
from tests.fakes import catalog


@pytest.fixture(scope="module")
def fa26_codes() -> set[str]:
    with pytest.MonkeyPatch.context() as patch:
        catalog.install(patch, real=True)
        from app.db import courses_repo

        return {c.course_id for c in courses_repo.all_courses()} | {
            "MATH 1910", "MATH 1920", "MATH 2940",
        }  # fmt: skip


def cases(suite: str, final: bool) -> list[dict]:
    return load_cases(suite, EvalConfig(final=final))


def test_final_sets_have_the_sizes_in_the_requirements():
    assert len(cases("routing", final=True)) == 50
    assert len(cases("session_memory", final=True)) == 5


@pytest.mark.parametrize("final", [False, True])
def test_routing_cases_are_valid(final, fa26_codes):
    seen = set()
    for raw in cases("routing", final):
        case = RoutingCase.model_validate(raw)
        assert case.id not in seen
        seen.add(case.id)
        assert case.intent is None or case.intent in INTENTS
        if case.scope:
            assert case.intent == "ask_course_info"
        assert set(find_course_ids(case.message)) <= fa26_codes, case.message
        assert not case.reviewed  # drafted; the team sets this after checking


@pytest.mark.parametrize("final", [False, True])
def test_conversations_are_valid(final, fa26_codes):
    for raw in cases("session_memory", final):
        conversation = Conversation.model_validate(raw)  # also rejects unknown expectations
        assert not conversation.reviewed
        for step in conversation.steps:
            text = json.dumps(step.model_dump())
            assert set(find_course_ids(text)) <= fa26_codes, text
            if "intent" in step.expect:
                assert step.expect["intent"] in INTENTS


def test_one_conversation_runs_past_20_turns_and_expects_the_summary():
    long = [
        Conversation.model_validate(raw)
        for raw in cases("session_memory", final=True)
        if sum(s["do"] == "say" for s in raw["steps"]) > 20
    ]
    assert len(long) == 1
    assert any(s.expect.get("summary") for s in long[0].steps)


def test_development_and_final_cases_do_not_overlap():
    for suite, key in (("routing", "message"), ("session_memory", "id")):
        dev = {json.dumps(c[key]) for c in cases(suite, final=False)}
        final = {json.dumps(c[key]) for c in cases(suite, final=True)}
        assert not dev & final, suite


def test_the_routing_cases_cover_every_intent_and_some_questions():
    final = [RoutingCase.model_validate(c) for c in cases("routing", final=True)]
    assert {c.intent for c in final} == set(INTENTS)
    assert sum(c.clarify for c in final) >= 3
    assert {c.scope for c in final if c.scope} == {"catalog", "materials"}


def test_the_app_never_reads_the_cases():
    """FR-EVAL-05: covered for imports by the boundary test (R8); here for file paths."""
    from pathlib import Path

    app = Path(__file__).parents[2] / "app"
    files = list(app.rglob("*.py"))
    assert len(files) > 20
    for path in files:
        assert "eval/cases" not in path.read_text(encoding="utf-8"), path
