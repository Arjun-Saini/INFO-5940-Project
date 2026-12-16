"""Traces as the trace viewer shows them (FR-TRC-02). No document text is ever in them."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class TraceSpan(BaseModel):
    name: str
    kind: Literal["step", "model", "tool"]
    duration_ms: int
    error: str | None = None
    attrs: dict[str, Any] = Field(default_factory=dict)


class TraceSummary(BaseModel):
    trace_id: str
    session_id: str
    started_at: datetime
    action: str
    intent: str | None
    agent: str | None
    has_error: bool
    latency_ms: int
    tokens: int
    tool_calls: int
    tool_errors: int


class TraceDetail(TraceSummary):
    error: str | None
    spans: list[TraceSpan]


class TraceStats(BaseModel):
    """Over the requests shown: what the developer page summarizes (README section 10)."""

    requests: int
    errors: int
    median_ms: int | None
    p95_ms: int | None
    tokens_per_request: float | None  # over requests that called a model
    tool_calls: int
    tool_errors: int
    by_intent: dict[str, int] = Field(default_factory=dict)

    @property
    def tool_error_rate(self) -> float | None:
        return self.tool_errors / self.tool_calls if self.tool_calls else None
