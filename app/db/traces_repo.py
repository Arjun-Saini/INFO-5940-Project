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


def recent(session_id: str | None, limit: int) -> list[dict[str, Any]]:
    """The newest traces first, of one session or, with None, of every session."""
    with get_conn() as conn:
        rows: list[dict[str, Any]] = conn.execute(
            "SELECT trace_id, session_id, created_at, intent, agent, has_error, "
            "total_latency_ms, data FROM traces "
            "WHERE %(session)s::text IS NULL OR session_id = %(session)s "
            "ORDER BY created_at DESC LIMIT %(limit)s",
            {"session": session_id, "limit": limit},
        ).fetchall()
    return rows
