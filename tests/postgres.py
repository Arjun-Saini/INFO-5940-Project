"""A throwaway schema in a real Postgres. Import `database` and `pytestmark` in a test module.

Set TEST_DATABASE_URL to run these tests. The server needs the pgvector extension: the README shows
how to start one in Docker.
"""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest

from app.config import get_settings
from app.db import migrate

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set"),
]


@pytest.fixture(autouse=True)
def database(monkeypatch):
    schema = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        joiner = "&" if "?" in URL else "?"
        monkeypatch.setenv(
            "DATABASE_URL", f"{URL}{joiner}options=-csearch_path%3D{schema}%2Cpublic"
        )
        get_settings.cache_clear()
        migrate.run()
        yield
        conn.execute(f"DROP SCHEMA {schema} CASCADE")
