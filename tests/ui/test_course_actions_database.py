"""The same two actions on real Postgres with the committed FA26 data."""

from __future__ import annotations

from app import service
from app.ingest import seed
from tests.fakes.catalog import DATA
from tests.fakes.session import SESSION
from tests.postgres import database, pytestmark  # noqa: F401
from tests.ui.test_course_actions import DEMO_COMPLETED


def test_course_list_and_details():
    seed.load(DATA)
    titles = {c.course_id: c.title for c in service.list_courses(SESSION).courses}
    assert set(DEMO_COMPLETED) <= set(titles)
    assert titles["CS 3780"] and titles["MATH 1920"] is None

    service.set_completed_courses(SESSION, DEMO_COMPLETED, [])
    (cs3700,) = service.course_details(SESSION, ["CS 3700"])
    assert cs3700.prereqs.status == "needs_confirmation" and cs3700.rule_uncertain
    assert "permission of instructor" in cs3700.prereqs.source_text
