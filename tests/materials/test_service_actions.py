"""The service actions for documents and deadlines (BR-34 to 38): US-11, US-14, US-15, MS-02."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app import service
from app.errors import LLMUnavailableError, UserFacingError
from app.models.events import EventEdit, EventStatus, NothingToExport
from app.state import save_state
from app.tools import deadlines, review, uploads
from app.tools.dates import NEW_YORK
from tests.fakes import materials as fake
from tests.fakes import session
from tests.fakes.session import SESSION

NAME = "cs3780-syllabus.pdf"
S = EventStatus
CONFIRM, PICK = EventEdit(action="confirm"), EventEdit(action="pick")
OTHER = "other-session"


def edit(value):
    return EventEdit(action="edit", interpreted=value)


def at(month, day, hour=23, minute=59):
    return datetime(2026, month, day, hour, minute, tzinfo=NEW_YORK)


@pytest.fixture(autouse=True)
def _kept(store):
    save_state(session.kept())
    save_state(session.kept().model_copy(update={"session_id": OTHER}))


def found(*items):
    return {"deadlines": [{"assignment": a, "wording": w} for a, w in items]}


DEMO = found(
    ("HW3", "due Friday of Week 6 at 11:59 PM"),
    ("Prelim 1", "Thursday of Week 8, in class"),
    ("Final project", "TBD"),
)


@pytest.fixture
def rows(model):
    """The review of the sample syllabus: HW3, Prelim 1, Final project."""
    document = service.upload_document(SESSION, fake.COURSE, NAME, fake.syllabus())
    model.structured = [found(), DEMO]
    return service.open_deadline_review(SESSION, document.document_id)


def again(row):
    """The same row, as the review shows it now."""
    shown = service.open_deadline_review(SESSION, row.event.document_id)
    return next(r for r in shown if r.event.event_id == row.event.event_id)


def refused(message, action, *args):
    with pytest.raises(UserFacingError) as caught:
        action(*args)
    assert str(caught.value) == message


# --- Uploading (US-11)


def test_uploading_and_listing():
    document = service.upload_document(SESSION, fake.COURSE, NAME, fake.syllabus())
    assert not document.already_uploaded
    assert service.upload_document(SESSION, fake.COURSE, NAME, fake.syllabus()).already_uploaded
    assert service.list_documents(SESSION) == [document]
    assert service.list_documents(OTHER) == []


def test_a_course_that_is_not_kept(library):
    refused(
        "Keep a schedule that contains CS 2110 first, then upload its syllabus.",
        service.upload_document, SESSION, "CS 2110", NAME, fake.syllabus(),
    )  # fmt: skip
    refused(
        "Keep a schedule that contains this course first, then upload its syllabus.",
        service.upload_document, SESSION, "<script>", NAME, fake.syllabus(),
    )  # fmt: skip
    assert library.documents == {}


def test_a_rejected_file_is_logged_without_its_content(storage):  # BR-02, MS-03
    data = b"%PDF-1.7\nmy secret essay"
    refused(uploads.UNREADABLE, service.upload_document, SESSION, fake.COURSE, NAME, data)
    logged = str(storage.traces[-1])
    assert f"'size': {len(data)}" in logged and "parser" in logged and "secret" not in logged


# --- The review (US-14)


def test_the_review_shows_the_demo_rows(rows):
    assert [(r.event.assignment, r.event.interpreted, r.event.status) for r in rows] == [
        ("HW3", at(10, 2), S.AWAITING_REVIEW),
        ("Prelim 1", date(2026, 10, 15), S.AWAITING_REVIEW),
        ("Final project", None, S.TBD),
    ]
    assert all(r.needs_attention for r in rows)  # the week-one date is the default one
    source = rows[0].source
    assert (source.document, source.section, source.pages) == (NAME, "Schedule", "5")
    assert "due Friday of Week 6 at 11:59 PM" in source.text


def test_the_model_being_down(model):  # BR-30
    document = service.upload_document(SESSION, fake.COURSE, NAME, fake.syllabus())
    model.structured = [LLMUnavailableError("x")]
    refused(deadlines.TRY_AGAIN, service.open_deadline_review, SESSION, document.document_id)
    model.structured = [found(), DEMO]
    assert len(service.open_deadline_review(SESSION, document.document_id)) == 3


def test_editing_and_confirming(rows, events):  # US-14
    event_id = rows[0].event.event_id
    edited = service.update_event(SESSION, event_id, edit(at(10, 2, 17, 0)))
    assert (edited.event.interpreted, edited.event.status) == (at(10, 2, 17, 0), S.AWAITING_REVIEW)
    assert edited.event.anchor_source is None and not edited.needs_attention
    confirmed = service.update_event(SESSION, event_id, CONFIRM)
    assert confirmed.event.status is S.CONFIRMED and not confirmed.needs_attention
    service.update_event(SESSION, event_id, CONFIRM)  # a second click changes nothing

    first, second = events.audit(SESSION, event_id)
    assert first.before["interpreted"].startswith("2026-10-02T23:59")
    assert first.after["interpreted"].startswith("2026-10-02T17:00")
    assert (second.before["status"], second.after["status"]) == ("awaiting_review", "confirmed")


def test_confirming_the_default_week_settles_it(rows):
    row = service.update_event(SESSION, rows[0].event.event_id, CONFIRM)
    assert row.event.anchor_source == "derived" and not row.needs_attention


def test_a_tbd_row_needs_a_date(rows):  # US-14, BR-36
    event_id = rows[2].event.event_id
    refused(review.NEEDS_DATE, service.update_event, SESSION, event_id, CONFIRM)
    row = service.update_event(SESSION, event_id, edit(date(2026, 12, 9)))
    assert (row.event.status, row.event.all_day) == (S.AWAITING_REVIEW, True)
    assert service.update_event(SESSION, event_id, CONFIRM).event.status is S.CONFIRMED


def test_editing_a_confirmed_row_needs_a_new_confirmation(rows):
    event_id = rows[0].event.event_id
    service.update_event(SESSION, event_id, CONFIRM)
    row = service.update_event(SESSION, event_id, edit(at(10, 3)))
    assert row.event.status is S.AWAITING_REVIEW


def test_times_are_kept_in_new_york(rows):
    value = datetime(2026, 10, 3, 3, 59, tzinfo=UTC)
    row = service.update_event(SESSION, rows[0].event.event_id, edit(value))
    assert row.event.interpreted == value and row.event.interpreted.tzinfo == NEW_YORK


def test_the_same_edit_again_is_not_recorded(rows, events):
    event_id = rows[0].event.event_id
    service.update_event(SESSION, event_id, edit(at(10, 5)))
    service.update_event(SESSION, event_id, edit(at(10, 5)))
    assert len(events.audit(SESSION, event_id)) == 1


def test_there_is_nothing_to_pick(rows):
    refused(review.NOTHING_TO_PICK, service.update_event, SESSION, rows[0].event.event_id, PICK)


def test_a_row_that_changed_meanwhile(rows, monkeypatch):
    from app.db import events_repo

    event = rows[0].event
    stale = event.model_copy(update={"interpreted": at(9, 1)})
    monkeypatch.setattr(events_repo, "get", lambda *_: stale)
    refused(review.STALE, service.update_event, SESSION, event.event_id, CONFIRM)


def test_other_sessions_are_refused(rows):  # MS-02
    event, document_id = rows[0].event, rows[0].event.document_id
    refused("That deadline isn't available.", service.update_event, OTHER, event.event_id, CONFIRM)
    refused("That document isn't available.", service.open_deadline_review, OTHER, document_id)
    assert again(rows[0]).event == event


def test_a_course_that_is_no_longer_kept(rows):
    save_state(session.kept("CS 4820-001"))
    refused("That document isn't available.", service.open_deadline_review, SESSION,
            rows[0].event.document_id)  # fmt: skip
    refused("That deadline isn't available.", service.update_event, SESSION,
            rows[0].event.event_id, CONFIRM)  # fmt: skip


# --- Conflicts (US-14)


@pytest.fixture
def handout(rows, model, store):
    """A second document that puts HW3 on October 5."""
    store.add("Homework 3 is due October 5", meta=fake.document("doc-2", filename="hw3.pdf"))
    model.structured = [found(("Homework 3", "October 5"))]
    (row,) = service.open_deadline_review(SESSION, "doc-2")
    return row


def test_a_conflict_shows_both_sources(rows, handout):
    hw3 = again(rows[0])
    assert hw3.event.status is handout.event.status is S.CONFLICT
    assert hw3.conflicts_with == [handout.event.event_id]
    assert handout.conflicts_with == [hw3.event.event_id]
    assert (hw3.source.document, handout.source.document) == (NAME, "hw3.pdf")


def test_a_conflict_must_be_picked_before_confirming(rows, handout, events):
    event_id = handout.event.event_id
    refused(review.NEEDS_PICK, service.update_event, SESSION, event_id, CONFIRM)
    row = service.update_event(SESSION, event_id, PICK)
    assert row.event.status is S.AWAITING_REVIEW and row.conflicts_with == []
    remaining = service.open_deadline_review(SESSION, rows[0].event.document_id)
    assert [r.event.assignment for r in remaining] == ["Prelim 1", "Final project"]
    (lost,) = events.audit(SESSION, event_id)[-1].after["picked_over"]  # BR-35
    assert (lost["document"], lost["section"], lost["pages"]) == (NAME, "Schedule", "5")
    assert lost["interpreted"].startswith("2026-10-02T23:59")
    assert service.update_event(SESSION, event_id, CONFIRM).event.status is S.CONFIRMED


def test_editing_does_not_settle_a_conflict(rows, handout, events):  # G10
    event_id = handout.event.event_id
    edited = service.update_event(SESSION, event_id, edit(at(10, 2)))  # now they agree
    assert edited.event.status is S.CONFLICT
    assert edited.conflicts_with == [rows[0].event.event_id]
    service.update_event(SESSION, event_id, PICK)
    assert events.get(SESSION, rows[0].event.event_id) is None  # no duplicate is left


def test_an_edit_can_cause_a_conflict(rows, model, store):  # G10
    store.add("Final project due December 9", meta=fake.document("doc-2", filename="final.pdf"))
    model.structured = [found(("Final Project", "December 9"))]
    (other,) = service.open_deadline_review(SESSION, "doc-2")
    assert other.event.status is S.AWAITING_REVIEW
    row = service.update_event(SESSION, rows[2].event.event_id, edit(date(2026, 12, 10)))
    assert row.event.status is again(other).event.status is S.CONFLICT


def test_a_confirmed_row_wins_or_loses_by_the_students_choice(rows, model, store, events):  # G6
    hw3 = service.update_event(SESSION, rows[0].event.event_id, CONFIRM)
    store.add("HW3 is due October 5", meta=fake.document("doc-2", filename="hw3.pdf"))
    model.structured = [found(("HW3", "October 5"))]
    (new,) = service.open_deadline_review(SESSION, "doc-2")
    contradicted = again(hw3)
    assert contradicted.event == hw3.event and contradicted.needs_attention
    assert contradicted.conflicts_with == [new.event.event_id]
    kept = service.update_event(SESSION, hw3.event.event_id, PICK)
    assert kept.event.status is S.CONFIRMED and not kept.needs_attention
    assert events.get(SESSION, new.event.event_id) is None


# --- The week-one date (US-14, BR-37)


def test_an_override_moves_unconfirmed_dates(rows, events):
    service.update_event(SESSION, rows[1].event.event_id, CONFIRM)
    moved = service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 31))
    assert [(r.event.interpreted, r.event.status) for r in moved] == [
        (at(10, 9), S.AWAITING_REVIEW),
        (date(2026, 10, 15), S.CONFIRMED),  # checked by the student, so it stays
        (None, S.TBD),
    ]
    assert moved[0].event.anchor_source == "override" and not moved[0].needs_attention
    (record,) = events.audit(SESSION, rows[0].event.event_id)
    assert record.after["anchor_source"] == "override"
    assert again(rows[0]) == moved[0]


def test_an_override_keeps_dates_the_student_typed(rows):  # G6
    service.update_event(SESSION, rows[0].event.event_id, edit(at(10, 4)))
    moved = service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 31))
    assert moved[0].event.interpreted == at(10, 4)


def test_an_override_keeps_a_conflict_that_is_still_there(rows, handout):
    moved = service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 31))
    assert len(moved) == 4  # every row of the course
    hw3 = next(r for r in moved if r.event.assignment == "HW3")
    assert hw3.event.interpreted == at(10, 9)
    assert hw3.conflicts_with == [handout.event.event_id]


def test_an_override_can_settle_a_conflict(rows, model, store):
    store.add("HW3 is due October 9 at 11:59 PM", meta=fake.document("doc-2"))
    model.structured = [found(("HW3", "October 9 at 11:59 PM"))]
    (other,) = service.open_deadline_review(SESSION, "doc-2")
    assert other.event.status is S.CONFLICT
    service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 31))
    assert again(other).event.status is again(rows[0]).event.status is S.AWAITING_REVIEW


def test_refused_overrides(rows, events):
    far = date(2026, 12, 25)
    refused(review.FAR_FROM_TERM, service.set_anchor_override, SESSION, fake.COURSE, far)
    with pytest.raises(UserFacingError, match="CS 2110 is not in the schedule"):
        service.set_anchor_override(SESSION, "CS 2110", date(2026, 8, 31))
    assert events.overrides == {} and events.records == []


# --- Export (US-15)


def test_exporting_what_was_confirmed(rows):
    assert isinstance(service.export_calendar(SESSION), NothingToExport)
    service.update_event(SESSION, rows[0].event.event_id, CONFIRM)
    file = service.export_calendar(SESSION)
    assert file.event_count == 1
    text = file.content.decode()
    assert "HW3" in text and "Prelim 1" not in text
    assert isinstance(service.export_calendar(OTHER), NothingToExport)


def test_an_unexpected_error_shows_no_details(rows, monkeypatch):  # NFR-SEC-15
    from app.db import events_repo

    def broken(*_):
        raise RuntimeError("password=hunter2 at /srv/app")

    monkeypatch.setattr(events_repo, "for_courses", broken)
    with pytest.raises(UserFacingError) as caught:
        service.export_calendar(SESSION)
    assert str(caught.value).startswith("Something went wrong.")
