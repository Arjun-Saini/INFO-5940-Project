"""U4's SQL against real Postgres."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from app import embeddings, service
from app.db import documents_repo, events_repo
from app.db.connection import get_conn
from app.db.events_repo import Change
from app.models.events import CandidateEvent, EventEdit, EventStatus
from app.state import save_state
from app.tools import documents, uploads
from app.tools.dates import NEW_YORK
from app.tools.materials import SearchMaterialsInput, search_materials
from tests.fakes import materials as fake
from tests.fakes import session
from tests.fakes.session import SESSION
from tests.postgres import database, pytestmark  # noqa: F401


@pytest.fixture(autouse=True)
def _sessions(database, monkeypatch):  # noqa: F811
    save_state(session.kept())
    save_state(session.kept().model_copy(update={"session_id": "other-session"}))
    fake.install_embeddings(monkeypatch)


def upload(data=None, session_id=SESSION):
    pdf = uploads.validate("cs3780-syllabus.pdf", data or fake.syllabus())
    return documents.ingest(session_id, fake.COURSE, pdf)


def count(table):
    with get_conn() as conn:
        return conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def test_a_document_comes_back_as_stored():
    meta = upload()
    assert documents_repo.get(SESSION, meta.document_id) == meta
    assert documents_repo.list_documents(SESSION, [fake.COURSE]) == [meta]
    assert documents_repo.list_documents(SESSION, ["CS 4820"]) == []
    chunks = documents_repo.get_chunks(SESSION, meta.document_id)
    assert [c.chunk_id.rpartition("-")[2] for c in chunks] == [
        str(n) for n in range(1, len(chunks) + 1)
    ]
    found = documents_repo.chunks_by_id(SESSION, [chunks[0].chunk_id])
    assert found == {chunks[0].chunk_id: chunks[0]}


def test_another_session_sees_nothing():  # MS-02
    meta = upload()
    chunk_id = documents_repo.get_chunks(SESSION, meta.document_id)[0].chunk_id
    other = "other-session"
    vector = embeddings.embed_query("late")
    assert documents_repo.get(other, meta.document_id) is None
    assert documents_repo.get_chunks(other, meta.document_id) == []
    assert documents_repo.chunks_by_id(other, [chunk_id]) == {}
    assert documents_repo.fts_search(other, "late", [fake.COURSE], [], 20) == []
    assert documents_repo.vector_search(other, vector, [fake.COURSE], [], 20) == []


def test_the_same_file_twice_is_one_document():
    upload()
    before = count("chunks")
    assert upload().already_uploaded
    assert (count("documents"), count("chunks")) == (1, before)


def test_a_failed_write_leaves_nothing():  # MS-03, BR-11
    meta = fake.document("doc-x")
    chunks = [fake.chunk("one", 1, meta=meta), fake.chunk("two", 2, meta=meta)]
    good, wrong_size = fake.vector("one"), [1.0, 2.0]
    with pytest.raises(Exception, match="dimensions"):
        documents_repo.insert(SESSION, meta, chunks, [good, wrong_size])
    assert (count("documents"), count("chunks")) == (0, 0)


def test_hybrid_search_finds_the_right_sections():
    meta = upload()
    context = session.kept().context()

    def first(query, **filters):
        output = search_materials(SearchMaterialsInput(queries=[query], **filters), context)
        assert len(output.passages) == 5
        return output.passages[0].chunk

    assert first("What's the late policy for CS 3780?").heading == "Late Policy"
    assert first("When is HW3 due?", document_ids=[meta.document_id]).heading == "Schedule"
    # Characters with a meaning in search syntax are harmless.
    assert first("late' | policy & (:* \\").heading == "Late Policy"


# --- Deadlines

NOW = datetime(2026, 10, 2, 23, 59, tzinfo=NEW_YORK)


def event(document, number, value=NOW, status=EventStatus.AWAITING_REVIEW, **fields):
    chunk = documents_repo.get_chunks(SESSION, document.document_id)[0]
    given = {
        "event_id": f"{document.document_id}-e{number}", "document_id": document.document_id,
        "course_id": fake.COURSE, "assignment": f"HW{number}", "original_wording": "Week 6",
        "interpreted": value, "all_day": value is not None and not isinstance(value, datetime),
        "source_chunk_id": chunk.chunk_id, "status": status, "anchor_source": "derived",
    }  # fmt: skip
    return CandidateEvent(**(given | fields))


def to(event, **fields):
    return Change(event, event.model_copy(update=fields))


@pytest.fixture
def document():
    return upload()


def stored():
    return events_repo.for_courses(SESSION, [fake.COURSE])


def test_events_come_back_as_stored_in_reading_order(document):
    rows = [event(document, n) for n in (10, 2)]
    rows += [event(document, 3, date(2026, 10, 15)), event(document, 4, None, EventStatus.TBD)]
    assert events_repo.store_extraction(SESSION, document.document_id, rows, [])
    assert stored() == [rows[1], rows[2], rows[3], rows[0]]
    assert events_repo.get(SESSION, rows[0].event_id) == rows[0]
    assert stored()[0].interpreted.tzinfo == NEW_YORK
    assert documents_repo.get(SESSION, document.document_id).deadlines_extracted


def test_a_document_is_extracted_once(document):  # BR-29
    assert events_repo.store_extraction(SESSION, document.document_id, [], [])
    late = [event(document, 1)]
    assert not events_repo.store_extraction(SESSION, document.document_id, late, [])
    assert not events_repo.store_extraction("other-session", document.document_id, late, [])
    assert stored() == []


def test_a_change_and_its_audit_record_go_together(document):  # FR-DL-07
    row = event(document, 1)
    events_repo.store_extraction(SESSION, document.document_id, [row], [])
    events_repo.save(SESSION, [to(row, interpreted=date(2026, 10, 3), all_day=True)])
    (record,) = events_repo.audit(SESSION, row.event_id)
    assert record.before["interpreted"].startswith("2026-10-02T23:59")
    assert record.after["interpreted"] == "2026-10-03" and record.at.tzinfo
    assert events_repo.audit("other-session", row.event_id) == []


def test_a_stale_change_saves_nothing(document):
    first, second = event(document, 1), event(document, 2)
    events_repo.store_extraction(SESSION, document.document_id, [first, second], [])
    old = second.model_copy(update={"interpreted": date(2026, 1, 1)})
    confirm = {"status": EventStatus.CONFIRMED}
    with pytest.raises(events_repo.StaleEventError):
        events_repo.save(SESSION, [to(first, **confirm), to(old, **confirm)], [first.event_id])
    with pytest.raises(events_repo.StaleEventError):
        events_repo.save("other-session", [to(first, **confirm)])
    events_repo.save("other-session", [], [first.event_id])  # deletes only its own
    assert stored() == [first, second] and count("event_audit") == 0


def test_a_confirmed_event_must_have_a_date(document):  # BR-36, the second check
    row = event(document, 1, None, EventStatus.TBD)
    events_repo.store_extraction(SESSION, document.document_id, [row], [])
    with pytest.raises(Exception, match="confirmed_has_a_date"):
        events_repo.save(SESSION, [to(row, status=EventStatus.CONFIRMED)])


def test_overrides(document):
    row = event(document, 1)
    events_repo.store_extraction(SESSION, document.document_id, [row], [])
    assert events_repo.get_override(SESSION, fake.COURSE) is None
    events_repo.set_override(SESSION, fake.COURSE, date(2026, 8, 31), [])
    moved = to(row, interpreted=date(2026, 10, 9), all_day=True, anchor_source="override")
    events_repo.set_override(SESSION, fake.COURSE, date(2026, 9, 1), [moved])
    assert events_repo.get_override(SESSION, fake.COURSE) == date(2026, 9, 1)
    assert events_repo.get_override("other-session", fake.COURSE) is None
    assert stored() == [moved.after]
    with pytest.raises(events_repo.StaleEventError):
        events_repo.set_override(SESSION, fake.COURSE, date(2026, 9, 2), [moved])
    assert events_repo.get_override(SESSION, fake.COURSE) == date(2026, 9, 1)


def test_the_demo_from_upload_to_calendar(model):
    """Steps 7 to 13 of the demo script on the real database, with a scripted model."""
    document = service.upload_document(SESSION, fake.COURSE, "a.pdf", fake.syllabus())
    items = [("HW3", "due Friday of Week 6 at 11:59 PM"), ("Final project", "TBD")]
    model.structured = [
        {"deadlines": []},
        {"deadlines": [{"assignment": a, "wording": w} for a, w in items]},
    ]
    hw3, final = service.open_deadline_review(SESSION, document.document_id)
    # This database has no term, so there is no week-one date until the student gives one.
    assert hw3.event.status is final.event.status is EventStatus.TBD
    service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 31))
    service.set_anchor_override(SESSION, fake.COURSE, date(2026, 8, 26))
    service.update_event(SESSION, hw3.event.event_id, EventEdit(action="confirm"))
    file = service.export_calendar(SESSION)
    assert b"20261002T235900" in file.content and file.event_count == 1
