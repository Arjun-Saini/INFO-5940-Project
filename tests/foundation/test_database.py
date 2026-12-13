"""The repositories against real Postgres, in a throwaway schema (NFR-TEST-03).

Set TEST_DATABASE_URL to run these. The server needs the pgvector extension: the README shows how
to start one in Docker.
"""

from __future__ import annotations

import os
import uuid
from datetime import date

import psycopg
import pytest
from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db import courses_repo, derived_repo, migrate, sessions_repo
from app.db.connection import get_conn
from app.embeddings import DIMENSIONS
from app.models.derived import PrereqRecord, RecordStatus
from app.state import SessionState, load_state, save_state
from app.tracing import Trace, record_trace
from tests.fakes import session
from tests.fakes.catalog import all_courses, all_prereqs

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
                    "INSERT INTO sections VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (term, s.section_id, s.course_id, s.component, meetings, s.start_date,
                     s.end_date, s.enroll_group),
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
        monkeypatch.setenv(
            "DATABASE_URL", f"{URL}{joiner}options=-csearch_path%3D{schema}%2Cpublic"
        )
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


# --- Tables added in 0002


def test_0002_applies_to_a_database_that_already_has_data(monkeypatch, tmp_path):
    with psycopg.connect(URL, autocommit=True) as conn:
        schema = f"test_{uuid.uuid4().hex[:12]}"
        conn.execute(f"CREATE SCHEMA {schema}")
        base = get_settings().database_url.get_secret_value().split("options=")[0]
        monkeypatch.setenv("DATABASE_URL", f"{base}options=-csearch_path%3D{schema}%2Cpublic")
        get_settings.cache_clear()
        real = migrate.MIGRATIONS
        (tmp_path / "0001_foundation.sql").write_bytes((real / "0001_foundation.sql").read_bytes())
        monkeypatch.setattr(migrate, "MIGRATIONS", tmp_path)
        assert migrate.run() == ["0001_foundation"]
        with get_conn() as old:
            old.execute(
                "INSERT INTO courses (term, course_id, title, credits_min, credits_max) "
                "VALUES ('FA26', 'CS 1110', 'Intro', 4, 4)"
            )
            old.execute(
                "INSERT INTO sections (term, section_id, course_id, component) "
                "VALUES ('FA26', 'CS 1110-001', 'CS 1110', 'LEC')"
            )
        monkeypatch.setattr(migrate, "MIGRATIONS", real)
        assert migrate.run() == ["0002_catalog_and_materials"]
        assert courses_repo.get_course("CS 1110").sections[0].enroll_group == 1
        conn.execute(f"DROP SCHEMA {schema} CASCADE")


def save_prereq(record: PrereqRecord, term="FA26") -> None:
    rule = Jsonb(record.rule.model_dump(mode="json")) if record.rule else None
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO prereq_records (term, course_id, status, rule, source_text, "
            "model_score, failed_checks) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (term, record.course_id, record.status, rule, record.source_text,
             record.model_score, record.failed_checks),
        )  # fmt: skip


def test_prerequisite_records_come_back_exactly_as_stored():
    load_catalog()
    for record in all_prereqs().values():
        save_prereq(record)
    assert derived_repo.get_prereqs(all_prereqs()) == all_prereqs()


def test_a_course_with_nothing_stored_is_missing():
    load_catalog(term="SP27")
    save_prereq(all_prereqs()["CS 1110"], term="SP27")  # "none", but for another term
    assert derived_repo.get_prereq("CS 1110").status is RecordStatus.MISSING


@pytest.mark.parametrize(
    "status, rule, score, checks",
    [
        ("trusted", None, 0.9, []),
        ("trusted", Jsonb(None), 0.9, []),
        ("trusted", Jsonb({"op": "course", "course": "CS 1110"}), None, []),
        ("trusted", Jsonb({"op": "course", "course": "CS 1110"}), 0.9, ["failed"]),
        ("uncertain", None, None, []),
        ("none", Jsonb({"op": "course", "course": "CS 1110"}), None, []),
        ("missing", None, None, ["failed"]),
        ("met", None, None, []),
    ],
)
def test_the_database_refuses_contradictory_records(status, rule, score, checks):  # BR-U0-06
    load_catalog()
    with pytest.raises(psycopg.errors.CheckViolation), get_conn() as conn:
        conn.execute(
            "INSERT INTO prereq_records (term, course_id, status, rule, model_score, "
            "failed_checks) VALUES ('FA26', 'CS 4780', %s, %s, %s, %s)",
            (status, rule, score, checks),
        )


def test_all_courses_and_the_term():
    assert derived_repo.get_term() is None
    load_catalog()
    with get_conn() as conn:
        conn.execute("INSERT INTO terms VALUES ('FA26', '2026-08-24', 'derived')")
    assert ids(courses_repo.all_courses()) == sorted(all_courses())
    assert derived_repo.get_term().anchor == date(2026, 8, 24)


def add_event(conn, status="confirmed", due_date="2026-10-02") -> None:
    conn.execute("INSERT INTO sessions (session_id, state) VALUES ('s1', '{}')")
    conn.execute(
        "INSERT INTO documents (document_id, session_id, course_id, filename, page_count) "
        "VALUES ('d1', 's1', 'CS 3780', 'syllabus.pdf', 5)"
    )
    conn.execute(
        "INSERT INTO chunks (chunk_id, document_id, page_start, page_end, text, embedding) "
        "VALUES ('c1', 'd1', 3, 4, 'Homework 3 is due Friday', %s::public.vector)",
        (str([0.1] * DIMENSIONS),),
    )
    conn.execute(
        "INSERT INTO events (event_id, session_id, document_id, course_id, assignment, "
        "original_wording, due_date, source_chunk_id, status) "
        "VALUES ('e1', 's1', 'd1', 'CS 3780', 'HW3', 'Friday', %s, 'c1', %s)",
        (due_date, status),
    )
    conn.execute("INSERT INTO event_audit (event_id, before, after) VALUES ('e1', '{}', '{}')")


def test_deleting_a_session_deletes_its_materials():  # BR-U0-10
    with get_conn() as conn:
        add_event(conn)
        conn.execute("DELETE FROM sessions")
        for table in ("documents", "chunks", "events", "event_audit"):
            assert conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] == 0


def test_a_confirmed_event_needs_a_date():  # BR-U0-11
    with pytest.raises(psycopg.errors.CheckViolation), get_conn() as conn:
        add_event(conn, due_date=None)
    with get_conn() as conn:
        add_event(conn, status="tbd", due_date=None)


def test_audit_records_cannot_be_changed():  # BR-U0-12
    with get_conn() as conn:
        add_event(conn)
    with pytest.raises(psycopg.errors.RaiseException), get_conn() as conn:
        conn.execute('UPDATE event_audit SET after = \'{"status": "tbd"}\'')
