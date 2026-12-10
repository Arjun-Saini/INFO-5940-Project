"""Stored request traces."""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.db.connection import get_conn


def insert(
    *,
    trace_id: str,
    session_id: str,
    intent: str | None,
    agent: str | None,
    has_error: bool,
    total_latency_ms: int,
    data: dict[str, Any],
) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO traces "
            "(trace_id, session_id, intent, agent, has_error, total_latency_ms, data) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (trace_id, session_id, intent, agent, has_error, total_latency_ms, Jsonb(data)),
        )
