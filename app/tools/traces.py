"""The trace viewer's data (FR-TRC-02) and the developer summary of README section 10: median and
95th-percentile latency, tokens per request and tool error rate."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.db import traces_repo
from app.models.traces import TraceDetail, TraceSpan, TraceStats, TraceSummary

# What every page load reads. Hidden unless asked for, so the requests stand out.
PAGE_LOADS = frozenset(
    {
        "get_session", "list_courses", "course_details", "list_documents", "conversation",
        "own_deadlines", "removed_deadlines", "week_ahead", "export_calendar",
    }
)  # fmt: skip
LIMIT = 300


def _detail(row: dict[str, Any]) -> TraceDetail:
    data = row["data"] or {}
    spans = [TraceSpan.model_validate(s) for s in data.get("spans", [])]
    tools = [s for s in spans if s.kind == "tool"]
    tokens = sum(
        int(s.attrs.get("prompt_tokens", 0)) + int(s.attrs.get("completion_tokens", 0))
        for s in spans
        if s.kind == "model"
    )
    started = data.get("started_at") or row["created_at"]
    return TraceDetail(
        trace_id=row["trace_id"],
        session_id=row["session_id"],
        started_at=started if isinstance(started, datetime) else datetime.fromisoformat(started),
        action=data.get("action", "?"),
        intent=row["intent"],
        agent=row["agent"],
        has_error=row["has_error"],
        latency_ms=row["total_latency_ms"],
        tokens=tokens,
        tool_calls=len(tools),
        tool_errors=sum(1 for s in tools if s.error),
        error=data.get("error"),
        spans=spans,
    )


def recent(session_id: str | None, *, page_loads: bool = False) -> list[TraceDetail]:
    found = [_detail(row) for row in traces_repo.recent(session_id, LIMIT)]
    return [t for t in found if page_loads or t.action not in PAGE_LOADS]


def summary(traces: Sequence[TraceSummary]) -> TraceStats:
    latencies = sorted(t.latency_ms for t in traces)
    with_model = [t.tokens for t in traces if t.tokens]
    return TraceStats(
        requests=len(traces),
        errors=sum(t.has_error for t in traces),
        median_ms=percentile(latencies, 50),
        p95_ms=percentile(latencies, 95),
        tokens_per_request=sum(with_model) / len(with_model) if with_model else None,
        tool_calls=sum(t.tool_calls for t in traces),
        tool_errors=sum(t.tool_errors for t in traces),
        by_intent=dict(Counter(t.intent or t.action for t in traces).most_common()),
    )


def percentile(ordered: Sequence[int], p: float) -> int | None:
    """Nearest rank, so every result is a latency that was measured."""
    if not ordered:
        return None
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]
