"""U4's SQL against real Postgres."""

from __future__ import annotations

import pytest

from app import embeddings
from app.db import documents_repo
from app.db.connection import get_conn
from app.state import save_state
from app.tools import documents, uploads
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
