"""Session state and chat messages."""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.db.connection import get_conn


def load(session_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT state FROM sessions WHERE session_id = %s", (session_id,)
        ).fetchone()
    return row["state"] if row else None


def save(session_id: str, state: dict[str, Any], messages: list[tuple[str, str]]) -> None:
    """Save the state and append `messages`, (role, content) pairs, in one transaction."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sessions (session_id, state) VALUES (%s, %s) "
            "ON CONFLICT (session_id) DO UPDATE SET state = EXCLUDED.state, updated_at = now()",
            (session_id, Jsonb(state)),
        )
        conn.cursor().executemany(
            "INSERT INTO messages (session_id, role, content) VALUES (%s, %s, %s)",
            [(session_id, role, content) for role, content in messages],
        )
