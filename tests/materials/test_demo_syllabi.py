"""The made-up syllabi in tests/fixtures/materials/demo, for trying the app by hand."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from app import service
from app.models.planning import Schedule
from app.state import save_state
from app.tools import uploads
from scripts.make_demo_syllabi import BANNER
from tests.fakes import session
from tests.fakes.session import SESSION

DEMO = Path(__file__).parents[1] / "fixtures" / "materials" / "demo"
EXPECTED = {
    "cs3780-fall26-syllabus.pdf": [
        "Final project report: due Wednesday, December 16 at 11:59 PM",
        "Final exam: Thursday, December 17, 2:00 PM",
    ],
    "cs3780-final-project-handout.pdf": ["due Thursday, December 17 at 5:00 PM"],
    "cs4787-fall26-syllabus.pdf": ["due Wednesday of Week 4", "TBD, announced in lecture"],
    "cs4820-fall26-syllabus.pdf": ["PS1 due Thu Sep 3", "Final exam Fri Dec 18, 9:00 AM"],
    "cs4744-fall26-syllabus.pdf": ["Quiz 10: Tuesday, December 15, in class"],
    "cs3110-fall26-syllabus.pdf": ["Final exam: Tuesday, December 15, 2:00 PM"],
}


def text(name: str) -> tuple[list[str], str]:
    with pymupdf.open(DEMO / name) as doc:
        pages = [page.get_text() for page in doc]
    return pages, " ".join(" ".join(pages).split())


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_each_file_is_text_marked_as_made_up_and_holds_its_deadlines(name):
    pages, words = text(name)
    assert all(BANNER in page for page in pages)
    for wording in EXPECTED[name]:
        assert wording in words, wording
    uploads.validate(name, (DEMO / name).read_bytes())  # passes the upload checks


def test_every_demo_file_is_listed_here():
    assert sorted(p.name for p in DEMO.glob("*.pdf")) == sorted(EXPECTED)


def test_a_demo_syllabus_can_be_uploaded_for_a_kept_course(store):
    state = session.kept()
    course = state.active_schedule.course_ids[0]
    save_state(state)
    data = (DEMO / "cs4820-fall26-syllabus.pdf").read_bytes()
    document = service.upload_document(SESSION, course, "cs4820-fall26-syllabus.pdf", data)
    assert document.page_count == 1 and not document.already_uploaded
    assert isinstance(state.active_schedule, Schedule)
