"""The trace viewer's data and the developer summary (FR-TRC-02, README section 10)."""

from __future__ import annotations

import pytest

from app import service
from app.tools.traces import percentile, summary
from app.tracing import Trace, record_trace
from tests.fakes.session import SESSION


def traced(action, *, session=SESSION, intent=None, tokens=0, tool_error=False, fail=False):
    trace = Trace(session_id=session, action=action, intent=intent)
    if tokens:
        with trace.span("qwen3:8b", kind="model") as span:
            span.set(prompt_tokens=tokens, completion_tokens=0)
    try:
        with trace.span("search_materials", kind="tool", arguments={"queries": ["HW3"]}):
            if tool_error:
                raise ValueError("boom")
    except ValueError:
        pass
    if fail:
        trace.error = "UserFacingError"
    record_trace(trace)
    return trace


def test_percentiles_are_measured_values():
    assert percentile([], 50) is None
    assert percentile([10, 20, 30, 40], 50) == 20 and percentile([10, 20, 30, 40], 95) == 40
    assert percentile(list(range(1, 101)), 95) == 95


def test_the_summary_counts_tokens_tools_and_errors(storage):
    traced("handle_message", intent="ask_deadline", tokens=1200, tool_error=True)
    traced("handle_message", intent="plan_schedule", tokens=800)
    traced("solve_confirmed", fail=True)
    shown = service.list_traces(SESSION)
    stats = summary(shown)
    assert stats.requests == 3 and stats.errors == 2  # a failed tool marks its trace too
    assert stats.tokens_per_request == 1000  # only requests that called a model
    assert (stats.tool_calls, stats.tool_errors) == (3, 1)
    assert stats.by_intent == {"ask_deadline": 1, "plan_schedule": 1, "solve_confirmed": 1}
    first = shown[-1]
    assert first.tool_calls == 1 and first.spans[1].attrs["arguments"] == {"queries": ["HW3"]}


def test_page_loads_are_hidden_unless_asked_for(storage):
    traced("get_session")
    traced("handle_message")
    assert [t.action for t in service.list_traces(SESSION)] == ["handle_message"]
    assert len(service.list_traces(SESSION, page_loads=True)) == 2


@pytest.mark.parametrize("allowed, seen", [(False, 1), (True, 2)])
def test_other_sessions_are_seen_only_when_the_setting_allows(storage, monkeypatch, allowed, seen):
    monkeypatch.setenv("TRACE_VIEWER_ALL_SESSIONS", str(allowed).lower())
    from app.config import get_settings

    get_settings.cache_clear()
    traced("handle_message")
    traced("handle_message", session="someone-else")
    assert len(service.list_traces(SESSION, all_sessions=True)) == seen
