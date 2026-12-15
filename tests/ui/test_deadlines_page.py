"""The Deadline review page (US-14, US-15)."""

from __future__ import annotations

from datetime import date, time

import pytest

from app import service
from app.errors import LLMUnavailableError
from app.models.events import EventStatus
from app.state import save_state
from tests.fakes import materials as fake
from tests.fakes import session
from tests.fakes.session import SESSION
from tests.ui.page import click, deadlines, shown

S = EventStatus
NAME = "cs3780-syllabus.pdf"
TRY_AGAIN = "Couldn't find the deadlines right now. Try again."


def found(*items):
    return {"deadlines": [{"assignment": a, "wording": w} for a, w in items]}


DEMO = found(
    ("HW3", "due Friday of Week 6 at 11:59 PM"),
    ("Prelim 1", "Thursday of Week 8, in class"),
    ("Final project", "TBD"),
)


@pytest.fixture
def document(store):
    save_state(session.kept())
    return service.upload_document(SESSION, fake.COURSE, NAME, fake.syllabus())


@pytest.fixture
def ids(document, model):
    """The event IDs of HW3, Prelim 1 and Final project."""
    model.structured = [found(), DEMO]
    rows = service.open_deadline_review(SESSION, document.document_id)
    return [r.event.event_id for r in rows]


@pytest.fixture
def rival(ids, store, model):
    """A handout that gives another date for HW3."""
    text = "HW3 is due October 5, 2026 at 5:00 PM"
    handout = fake.document("doc-2", filename="handout.pdf")
    store.add(text, meta=handout)
    model.structured = [found(("HW3", text))]
    (row,) = service.open_deadline_review(SESSION, "doc-2")
    assert row.event.status is S.CONFLICT
    return row.event.event_id


def status(event_id, document_id=None):
    documents = [document_id] if document_id else [
        d.document_id for d in service.list_documents(SESSION)
    ]  # fmt: skip
    rows = [r for d in documents for r in service.open_deadline_review(SESSION, d)]
    return next((r.event for r in rows if r.event.event_id == event_id), None)


def test_without_documents_the_page_says_what_to_do():
    assert "Upload a syllabus" in shown(deadlines(session.kept()))


def test_finding_deadlines_is_a_button_and_a_failure_can_be_retried(document, model):
    page = deadlines()
    model.structured = [LLMUnavailableError("x")]
    click(page, "deadlines-find")
    assert TRY_AGAIN in shown(page)
    model.structured = [found(), DEMO]
    click(page, "deadlines-find")
    assert TRY_AGAIN not in shown(page) and "**HW3**" in shown(page)


def test_every_row_shows_wording_date_status_source_and_attention(ids):
    text = shown(deadlines())
    for expected in (
        "Syllabus says: due Friday of Week 6 at 11:59 PM",
        "Fri, Oct 2, 2026, 11:59 PM ET",
        "Thu, Oct 15, 2026, all day",
        "No date yet",
        "To be decided",
        "Counted from the term's first week",
        "**cs3780-syllabus.pdf**, Schedule, p. 5",
    ):
        assert expected in text, expected
    assert text.count("Needs attention") == 3 and text.count("Awaiting review") == 2


def test_confirming_a_row_and_downloading(ids):
    page = deadlines()
    assert "no confirmed deadlines" in shown(page) and not page.get("download_button")
    click(page, f"deadline-{ids[0]}-confirm")
    assert status(ids[0]).status is S.CONFIRMED and status(ids[1]).status is S.AWAITING_REVIEW
    assert "Confirmed" in shown(page)
    assert page.get("download_button")[0].label == "Download 1 confirmed deadline (.ics)"
    assert f"deadline-{ids[0]}-confirm" not in [b.key for b in page.button]


def test_a_row_without_a_date_cannot_be_confirmed_until_one_is_entered(ids):
    page, key = deadlines(), f"deadline-{ids[2]}"
    assert page.button(key=f"{key}-confirm").disabled
    page.date_input(key=f"{key}-date").set_value(date(2026, 12, 10)).run()
    click(page, f"{key}-save")
    assert status(ids[2]).interpreted == date(2026, 12, 10) and status(ids[2]).all_day
    click(page, f"{key}-confirm")
    assert status(ids[2]).status is S.CONFIRMED


def test_the_editor_starts_from_the_current_date_in_new_york_time(ids):
    page, key = deadlines(), f"deadline-{ids[0]}"
    assert page.date_input(key=f"{key}-date").value == date(2026, 10, 2)
    assert page.time_input(key=f"{key}-time").value == time(23, 59)
    page.time_input(key=f"{key}-time").set_value(time(17, 0)).run()
    click(page, f"{key}-save")
    assert status(ids[0]).interpreted.isoformat() == "2026-10-02T17:00:00-04:00"
    assert page.time_input(key=f"deadline-{ids[1]}-time").value is None


def test_week_one_moves_dates_and_the_editor_follows(ids):
    page = deadlines()
    page.date_input(key=f"deadlines-anchor-{fake.COURSE}").set_value(date(2026, 8, 31)).run()
    click(page, "deadlines-anchor-save")
    assert "Fri, Oct 9, 2026, 11:59 PM ET" in shown(page)
    assert status(ids[0]).status is S.AWAITING_REVIEW
    assert page.date_input(key=f"deadline-{ids[0]}-date").value == date(2026, 10, 9)


def test_a_week_one_far_from_the_term_is_refused(ids):
    page = deadlines()
    page.date_input(key=f"deadlines-anchor-{fake.COURSE}").set_value(date(2027, 8, 31)).run()
    click(page, "deadlines-anchor-save")
    assert "That date is too far from the start of the term." in shown(page)


@pytest.mark.parametrize("pick", ["this", "other"])
def test_a_conflict_shows_both_sources_until_one_is_picked(ids, document, rival, pick):
    page = deadlines()
    page.selectbox(key="deadlines-document").set_value(document.document_id).run()
    text = shown(page)
    assert "Another source gives a different date." in text
    assert "**handout.pdf** says HW3 is due October 5, 2026 at 5:00 PM" in text
    assert f"deadline-{ids[0]}-confirm" not in [b.key for b in page.button]

    key = f"deadline-{ids[0]}-pick" if pick == "this" else f"deadline-{rival}-rival-pick"
    click(page, key)
    kept, gone = (ids[0], rival) if pick == "this" else (rival, ids[0])
    assert status(kept).status is S.AWAITING_REVIEW and status(gone) is None
    assert "Another source" not in shown(page)


def test_a_change_in_another_tab_is_explained(ids, monkeypatch):
    page = deadlines()

    def stale(*_):
        raise service.UserFacingError("This deadline has changed. Reload the review.")

    monkeypatch.setattr(service, "update_event", stale)
    click(page, f"deadline-{ids[0]}-confirm")
    assert "This deadline has changed." in shown(page)


def test_hostile_syllabus_text_is_only_text(store, model):  # MS-01
    save_state(session.kept())
    bad = "![x](http://evil.example) due Friday of Week 6"
    store.add(f"HW3 {bad}", meta=fake.document("doc-3", filename="<b>x</b>.pdf"))
    model.structured = [found(("HW3", bad))]
    service.open_deadline_review(SESSION, "doc-3")
    page = deadlines()
    assert bad in shown(page)
    assert not any("](http" in m.value or "<b>" in m.value for m in page.markdown)
