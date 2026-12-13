"""Settings, errors, tracing, the LLM wrapper and session state."""

from __future__ import annotations

import json
from types import SimpleNamespace

import ollama
import pytest
from hypothesis import given
from pydantic import BaseModel, ValidationError

from app import llm
from app.config import Settings, get_settings
from app.errors import LLMUnavailableError, StructuredOutputError, UserFacingError, top_level
from app.models.agent import ToolFailure
from app.models.chat import RouteDecision
from app.state import MAX_TURNS, SessionState, load_state, save_state
from app.tracing import record_trace
from tests import strategies
from tests.fakes import session

# --- Settings


@pytest.mark.parametrize("password", ["", "change-me"])
def test_refuses_to_start_on_the_placeholder_password(monkeypatch, password):
    monkeypatch.setenv("POSTGRES_PASSWORD", password)
    with pytest.raises(ValidationError, match="POSTGRES_PASSWORD"):
        Settings()


def test_refuses_a_placeholder_inside_the_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:change-me@db/x")
    with pytest.raises(ValidationError):
        Settings()


def test_the_shells_term_variable_does_not_change_the_course_term(monkeypatch):
    monkeypatch.setenv("TERM", "xterm-256color")
    assert Settings().course_term == "FA26"


def test_lists_and_ranges_are_read_from_text(monkeypatch):
    monkeypatch.setenv("TOPIC_TAGS", "ML, ai ,,systems")
    monkeypatch.setenv("DEFAULT_CREDIT_RANGE", "9-15")
    assert Settings().topic_tags == ("ml", "ai", "systems")
    assert Settings().credit_bounds == (9, 15)


def test_the_example_env_file_works_once_a_password_is_set(monkeypatch, tmp_path):
    from tests.foundation.test_boundaries import ROOT

    monkeypatch.delenv("POSTGRES_PASSWORD")
    example = (ROOT / ".env.example").read_text()
    (tmp_path / ".env").write_text(example.replace("change-me", "real"))
    settings = Settings(_env_file=tmp_path / ".env")
    assert settings.postgres_password.get_secret_value() == "real"
    assert settings.ollama_host == "http://localhost:11434"  # reachable from this machine


# --- Errors


def test_unexpected_errors_become_generic_and_are_logged_without_their_message(trace, capsys):
    private = "".join(["sec", "ret"])
    with pytest.raises(UserFacingError) as caught, top_level(trace):
        raise RuntimeError(private)
    assert "secret" not in str(caught.value)
    assert trace.trace_id[:8] in str(caught.value)
    assert trace.error == "RuntimeError"
    assert "secret" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "kind, shown", [("unavailable", True), ("unknown_id", True), ("failed", False)]
)
def test_only_messages_written_for_students_are_shown(trace, kind, shown):
    with pytest.raises(UserFacingError) as caught, top_level(trace):
        raise ToolFailure(kind, "the message")
    assert ("the message" in str(caught.value)) is shown


# --- Tracing


def test_a_failing_trace_store_does_not_break_the_request(trace, monkeypatch):
    from app.db import traces_repo

    def broken(**_):
        raise ConnectionError

    monkeypatch.setattr(traces_repo, "insert", broken)
    record_trace(trace)


def test_long_values_are_clipped(trace):
    with trace.span("x", query="a" * 9999) as span:
        pass
    assert len(span.attrs["query"]) == 500


def test_failed_spans_are_marked(trace, storage):
    with pytest.raises(ValueError), trace.span("x"):
        raise ValueError
    record_trace(trace)
    assert storage.traces[0]["has_error"]


# --- LLM wrapper


class Answer(BaseModel):
    value: int


class Client:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def chat(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            message=SimpleNamespace(content=reply, tool_calls=None),
            prompt_eval_count=10,
            eval_count=5,
        )


def use(monkeypatch, *replies) -> Client:
    client = Client(*replies)
    monkeypatch.setattr(llm, "_client", lambda: client)
    return client


def test_every_call_sets_context_temperature_and_thinking(monkeypatch, trace):
    client = use(monkeypatch, "hi")
    llm.chat("m", [], trace=trace)
    request = client.requests[0]
    assert request["options"] == {"num_ctx": 8192, "temperature": 0}
    assert request["think"] is False
    assert trace.total_tokens == 15


def test_invalid_json_is_retried_once_with_the_problem(monkeypatch, trace):
    client = use(monkeypatch, '{"value": "x"}', '{"value": 3}')
    assert llm.chat_structured("m", [], Answer, trace=trace).value == 3
    assert "value" in client.requests[1]["messages"][-1]["content"]


def test_invalid_json_twice_is_a_structured_failure(monkeypatch, trace):
    use(monkeypatch, "nope", "nope")
    with pytest.raises(StructuredOutputError):
        llm.chat_structured("m", [], Answer, trace=trace)


@pytest.mark.parametrize(
    "error, expected",
    [
        (ConnectionError(), "Ollama is running"),
        (ollama.ResponseError("not found", 404), "ollama pull m"),
        (ollama.ResponseError("boom", 500), "returned an error"),
    ],
)
def test_model_problems_tell_the_student_what_to_do(monkeypatch, trace, error, expected):
    use(monkeypatch, error)
    with pytest.raises(LLMUnavailableError, match=expected):
        llm.chat("m", [], trace=trace)


# --- State


@given(strategies.states)
def test_session_state_survives_json(state):
    assert SessionState.model_validate_json(state.model_dump_json()) == state


@given(strategies.decisions)
def test_route_decisions_survive_json(decision):
    assert RouteDecision.model_validate_json(decision.model_dump_json()) == decision


@given(strategies.states)
def test_saving_then_loading_returns_the_same_state(state):
    from tests.fakes.storage import Storage

    with pytest.MonkeyPatch.context() as patch:
        Storage().install(patch)
        save_state(state)
        assert load_state(state.session_id) == state


def test_only_recent_turns_are_kept_but_every_message_is_stored_once(storage):
    """The limit is applied by app.memory after each turn (BR-27). Here the summarizer cannot
    reach a model, so the oldest turns are dropped instead of folded."""
    from app import memory
    from app.tracing import Trace

    state = session.new()
    for number in range(MAX_TURNS + 5):
        state.append_turn(f"q{number}", f"a{number}")
        memory.summarize_if_needed(state, trace=Trace(session_id=state.session_id, action="t"))
        save_state(state)
    assert len(state.turns) == MAX_TURNS
    assert state.turns[-1].user == f"q{MAX_TURNS + 4}"
    assert len(storage.messages) == 2 * (MAX_TURNS + 5)


def test_state_from_an_incompatible_version_starts_over(storage):
    storage.states["s"] = json.dumps({"schema_version": 99, "session_id": "s"})
    assert load_state("s") == SessionState(session_id="s")


def test_agents_see_at_most_six_turns():
    state = session.new()
    for number in range(10):
        state.append_turn(f"q{number}", "a")
    assert [m["content"] for m in state.conversation() if m["role"] == "user"][0] == "q4"


def test_settings_are_cached():
    assert get_settings() is get_settings()
