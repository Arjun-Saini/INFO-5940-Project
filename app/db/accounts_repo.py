"""Accounts: a username, a password hash and the session the account owns."""

from __future__ import annotations

from typing import Any

import psycopg

from app.db.connection import get_conn


def create(username: str, password_hash: str, session_id: str) -> bool:
    """False if the username is taken."""
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO accounts (username, password_hash, session_id) VALUES (%s, %s, %s)",
                (username, password_hash, session_id),
            )
    except psycopg.errors.UniqueViolation:
        return False
    return True


def find(username: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row: dict[str, Any] | None = conn.execute(
            "SELECT username, password_hash, session_id FROM accounts WHERE username = %s",
            (username,),
        ).fetchone()
    return row


def owner(session_id: str) -> str | None:
    """The username of the account that owns this session, if any."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT username FROM accounts WHERE session_id = %s", (session_id,)
        ).fetchone()
    return row["username"] if row else None
