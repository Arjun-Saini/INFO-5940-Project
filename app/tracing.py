"""Request traces and the JSON logger.

Traces hold names, arguments, IDs, timings and token counts. They never hold document text or
tool results (FR-TRC-03).
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr

from app.db import traces_repo

MAX_ATTR_CHARS = 500


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "trace_id": getattr(record, "trace_id", None),
                "message": record.getMessage(),
            }
        )


def get_logger(name: str) -> logging.Logger:
    root = logging.getLogger("coursepilot")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_JsonFormatter())
        root.addHandler(handler)
        root.setLevel(logging.INFO)
        root.propagate = False
    return root.getChild(name)


def _clip(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_ATTR_CHARS]
    if isinstance(value, dict):
        return {str(k)[:100]: _clip(v) for k, v in list(value.items())[:30]}
    if isinstance(value, list | tuple):
        return [_clip(v) for v in value[:30]]
    return value


class Span(BaseModel):
    name: str
    kind: Literal["step", "model", "tool"] = "step"
    attrs: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0
    error: str | None = None

    def set(self, **attrs: Any) -> None:
        self.attrs.update(_clip(attrs))


class Trace(BaseModel):
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    action: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    intent: str | None = None
    agent: str | None = None
    spans: list[Span] = Field(default_factory=list)
    error: str | None = None
    total_latency_ms: int = 0
    _started: float = PrivateAttr(default_factory=time.perf_counter)

    @contextmanager
    def span(
        self, name: str, *, kind: Literal["step", "model", "tool"] = "step", **attrs: Any
    ) -> Iterator[Span]:
        span = Span(name=name, kind=kind)
        span.set(**attrs)
        self.spans.append(span)
        started = time.perf_counter()
        try:
            yield span
        except Exception as exc:
            span.error = type(exc).__name__
            raise
        finally:
            span.duration_ms = int((time.perf_counter() - started) * 1000)

    @property
    def total_tokens(self) -> int:
        return sum(
            s.attrs.get("prompt_tokens", 0) + s.attrs.get("completion_tokens", 0)
            for s in self.spans
            if s.kind == "model"
        )

    def finish(self) -> None:
        self.total_latency_ms = int((time.perf_counter() - self._started) * 1000)


def record_trace(trace: Trace) -> None:
    """Save a finished trace. A storage failure is logged and never breaks the request."""
    trace.finish()
    try:
        traces_repo.insert(
            trace_id=trace.trace_id,
            session_id=trace.session_id,
            intent=trace.intent,
            agent=trace.agent,
            has_error=trace.error is not None or any(s.error for s in trace.spans),
            total_latency_ms=trace.total_latency_ms,
            data=trace.model_dump(mode="json"),
        )
    except Exception as exc:
        get_logger("tracing").error(
            "could not save trace: %s", type(exc).__name__, extra={"trace_id": trace.trace_id}
        )
