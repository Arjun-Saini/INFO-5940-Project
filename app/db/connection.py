"""Postgres connections."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings

Connection = psycopg.Connection[dict[str, Any]]


@contextmanager
def get_conn() -> Iterator[Connection]:
    """Commits on success, rolls back on error, always closes."""
    url = get_settings().database_url.get_secret_value()
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=5) as conn:
        yield conn


class DatabaseUnavailableError(Exception):
    """Postgres could not be reached in time."""


def wait_until_ready(timeout_s: float) -> None:
    """Wait for Postgres to accept connections. It starts more slowly than the app."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with get_conn() as conn:
                conn.execute("SELECT 1")
            return
        except psycopg.OperationalError as exc:
            if time.monotonic() >= deadline:
                raise DatabaseUnavailableError(
                    f"Could not connect to the database within {timeout_s:g} seconds. "
                    "Check that it is running and that the password matches."
                ) from exc
            time.sleep(0.5)
