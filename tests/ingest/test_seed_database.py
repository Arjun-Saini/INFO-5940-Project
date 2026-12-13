"""The seed against real Postgres (US-17, MC-04). See tests/postgres.py for how to run these."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app import startup
from app.config import get_settings
from app.db import courses_repo, derived_repo
from app.db.connection import get_conn
from app.ingest import cache, derive, seed
from app.ingest.cache import CourseDerivations, DerivedFile
from app.ingest.sources.base import CatalogExport
from app.models.derived import RecordStatus
from tests.ingest.test_run import GOOD, ML, TEXT, course
from tests.postgres import database, pytestmark  # noqa: F401

TABLES = ("courses", "sections", "topic_tags", "prereq_records", "terms")


def save(tmp_path, *courses, derived=None):
    export = CatalogExport(
        term="FA26", source="test", fetched_at=datetime.now(UTC), courses=courses
    )
    cache.save_export(tmp_path, export)
    cache.save(tmp_path, DerivedFile(term="FA26", courses=derived or {}))


def rows():
    """Everything the seed writes, apart from the load time."""
    with get_conn() as conn:
        found = {t: conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2, 3").fetchall() for t in TABLES}
    for row in found["terms"]:
        del row["loaded_at"]
    return found


@pytest.fixture
def made(model, trace):
    item = course(
        enrollment_note="Enrollment limited to: Computer Science majors.",
        forbidden_overlaps=["ORIE 3741"],
        cross_listings=["CS 5780"],
    )
    model.structured = [GOOD, ML]
    return item, CourseDerivations(
        prereq=derive.prereq_rule(TEXT, "qwen3:8b", trace),
        tags=derive.topic_tags(cache.tag_text(item), get_settings().topic_tags, "qwen3:8b", trace),
    )


def test_the_seed_loads_everything_and_can_run_twice(tmp_path, made):
    item, derivations = made
    free = course("CS 1110", "", title="Intro")
    unknown = course("CS 4999", None, title="Research")
    save(tmp_path, item, free, unknown, derived={"CS 3780": derivations})
    report = seed.load(tmp_path)
    assert report.prereqs == {"trusted": 1, "none": 1, "missing": 1}

    stored = courses_repo.get_course("CS 3780")
    assert stored.enrollment_note == item.enrollment_note
    assert stored.forbidden_overlaps == ["ORIE 3741"] and stored.cross_listings == ["CS 5780"]
    assert stored.sections == item.sections
    assert [t.tag for t in stored.topic_tags] == ["ml"]
    assert courses_repo.get_course("CS 4999").prereq_text is None
    assert derived_repo.get_prereq("CS 3780").status is RecordStatus.TRUSTED
    assert derived_repo.get_prereq("CS 4999").status is RecordStatus.MISSING
    assert derived_repo.get_term().anchor == date(2026, 8, 24)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM prereq_records WHERE course_id = 'CS 3780'").fetchone()
    assert row["model"] == "qwen3:8b" and row["input_hash"] == derivations.prereq.input_hash

    before = rows()
    seed.load(tmp_path)
    assert rows() == before


def test_the_seed_replaces_what_changed(tmp_path, monkeypatch):
    save(tmp_path, course(), course("CS 1110", ""))
    seed.load(tmp_path)
    save(tmp_path, course(title="New title"))
    monkeypatch.setenv("TERM_START", "2026-08-31")
    get_settings.cache_clear()
    seed.load(tmp_path)
    assert [c.title for c in courses_repo.all_courses()] == ["New title"]
    term = derived_repo.get_term()
    assert (term.anchor, term.anchor_source) == (date(2026, 8, 31), "override")


def test_an_edited_rule_is_not_loaded_as_trusted(tmp_path, made):  # MC-04
    item, derivations = made
    derivations.prereq.payload.rule.op = "or"
    save(tmp_path, item, derived={"CS 3780": derivations})
    seed.load(tmp_path)
    assert derived_repo.get_prereq("CS 3780").status is RecordStatus.UNCERTAIN


def test_a_failed_seed_keeps_the_old_rows(tmp_path, monkeypatch):
    save(tmp_path, course())
    seed.load(tmp_path)
    before = rows()
    save(tmp_path, course("CS 4820"))

    def fail(*_):
        raise RuntimeError

    monkeypatch.setattr(derived_repo, "replace_term_info", fail)
    with pytest.raises(RuntimeError):
        seed.load(tmp_path)
    assert rows() == before


def test_startup_loads_the_data(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(startup, "DATA_DIR", tmp_path)
    assert startup.prepare() == 0
    assert courses_repo.all_courses() == []  # no data yet is only a warning
    save(tmp_path, course())
    assert startup.prepare() == 0
    assert len(courses_repo.all_courses()) == 1
