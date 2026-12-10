"""Postgres connections."""

from __future__ import annotations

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
