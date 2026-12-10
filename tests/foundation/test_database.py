"""The repositories against real Postgres, in a throwaway schema (NFR-TEST-03).

Set TEST_DATABASE_URL to run these, for example postgresql://postgres@localhost/postgres
"""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db import courses_repo, migrate, sessions_repo
from app.db.connection import get_conn
from app.state import SessionState, load_state, save_state
from app.tracing import Trace, record_trace
from tests.fakes import session
from tests.fakes.catalog import all_courses

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.db,
    pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set"),
]


def load_catalog(term="FA26"):
    with get_conn() as conn:
        for c in all_courses().values():
            conn.execute(
                "INSERT INTO courses (term, course_id, title, description, cross_listings, "
                "credits_min, credits_max, prereq_text) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (term, c.course_id, c.title, c.description, c.cross_listings, c.credits_min,
                 c.credits_max, c.prereq_text),
            )  # fmt: skip
            for s in c.sections:
                meetings = Jsonb([m.model_dump(mode="json") for m in s.meetings])
                conn.execute(
                    "INSERT INTO sections VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (term, s.section_id, s.course_id, s.component, meetings, s.start_date,
                     s.end_date),
                )  # fmt: skip
            for t in c.topic_tags:
                conn.execute(
                    "INSERT INTO topic_tags VALUES (%s,%s,%s,%s,%s,%s)",
                    (term, c.course_id, t.tag, t.confidence, t.justification, t.uncertain),
                )


@pytest.fixture(autouse=True)
def database(monkeypatch):
    schema = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        joiner = "&" if "?" in URL else "?"
        monkeypatch.setenv("DATABASE_URL", f"{URL}{joiner}options=-csearch_path%3D{schema}")
        get_settings.cache_clear()
        migrate.run()
        yield
        conn.execute(f"DROP SCHEMA {schema} CASCADE")


def ids(courses):
    return [c.course_id for c in courses]


def test_migrating_twice_changes_nothing():
    assert migrate.run() == []


def test_courses_come_back_exactly_as_stored():
    load_catalog()
    for expected in all_courses().values():
        actual = courses_repo.get_course(expected.course_id)
        assert actual.sections == expected.sections
        assert actual.prereq_text == expected.prereq_text
        assert [t.tag for t in actual.topic_tags] == sorted(t.tag for t in expected.topic_tags)
    assert courses_repo.get_course("CS 9999") is None


def test_only_the_configured_term_is_visible():
    load_catalog(term="SP27")
    assert courses_repo.get_course("CS 4780") is None
    assert courses_repo.search("machine learning") == []


def test_search_ranking():
    load_catalog()
    assert ids(courses_repo.search("is CS 4820 about machine learning"))[0] == "CS 4820"
    ml = ids(courses_repo.search("ML electives"))
    assert set(ml[:3]) == {"CS 4740", "CS 4780", "CS 4782"}  # trusted
    assert set(ml[3:]) == {"CS 4300", "CS 4670", "CS 4786"}  # uncertain
    assert "CS 4780" in ids(courses_repo.search("machine learning"))
    assert ids(courses_repo.search("encrypting signature"))[0] == "CS 4830"  # word forms


def test_search_filters():
    load_catalog()
    assert all(i.startswith("CS 2") for i in ids(courses_repo.search("programming", level=2000)))
    assert ids(courses_repo.search("independent research", credits=2)) == ["CS 4999"]
    assert len(courses_repo.search("machine learning", limit=2)) == 2


@pytest.mark.parametrize("query", ["", "the", "'; DROP TABLE courses; --", "a & | !( :*", "%_\\"])
def test_odd_queries_are_harmless(query):
    load_catalog()
    courses_repo.search(query)
    assert courses_repo.get_course("CS 4780")


def test_trusted_tags_come_first():
    load_catalog()
    uncertain = [
        next(t.uncertain for t in c.topic_tags if t.tag == "ml")
        for c in courses_repo.courses_with_tag("ml")
    ]
    assert uncertain == sorted(uncertain) and len(uncertain) == 6


def test_session_round_trip():
    state = session.kept()
    state.session_id = "abc"
    state.append_turn("hi", "hello")
    save_state(state)
    save_state(state)  # saving again must not repeat messages
    assert load_state("abc") == state
    assert load_state("other") == SessionState(session_id="other")
    with get_conn() as conn:
        rows = conn.execute("SELECT role, content FROM messages ORDER BY id").fetchall()
    assert [tuple(r.values()) for r in rows] == [("user", "hi"), ("assistant", "hello")]


def test_a_failed_save_leaves_nothing_behind():
    with pytest.raises(psycopg.errors.CheckViolation):
        sessions_repo.save("abc", {}, [("nobody", "x")])
    assert sessions_repo.load("abc") is None


def test_traces_are_stored():
    trace = Trace(session_id="abc", action="handle_message", intent="ask_deadline")
    record_trace(trace)
    with get_conn() as conn:
        row = conn.execute("SELECT intent, has_error, data FROM traces").fetchone()
    assert row["intent"] == "ask_deadline" and not row["has_error"]
    assert Trace.model_validate(row["data"]).trace_id == trace.trace_id
