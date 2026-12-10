"""Applies the ordered plain-SQL files in migrations/, once each.

Units own number ranges (unit-of-work.md): 00xx Foundation, 01xx ingestion, 02xx solver,
03xx planner, 04xx materials, 05xx UI.
"""

from __future__ import annotations

from pathlib import Path

from app.db.connection import get_conn

MIGRATIONS = Path(__file__).parent / "migrations"
_LOCK_KEY = 5940


def run() -> list[str]:
    """Apply what is missing, in one transaction. Returns the versions applied."""
    applied: list[str] = []
    with get_conn() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY)")
        done = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.stem not in done:
                conn.execute(path.read_bytes())
                conn.execute("INSERT INTO schema_migrations VALUES (%s)", (path.stem,))
                applied.append(path.stem)
    return applied


if __name__ == "__main__":
    run()
