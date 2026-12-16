"""In-memory documents and events, with the same functions as the repositories, and a fake
embedding model. The SQL itself is tested in tests/materials/test_materials_database.py."""

from __future__ import annotations

import math
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from app import embeddings
from app.db import documents_repo, events_repo
from app.db.events_repo import StaleEventError
from app.models.events import CandidateEvent, EventAudit, EventStatus
from app.models.materials import Chunk, DocumentMeta
from tests.fakes.session import SESSION

FOLDER = Path(__file__).parents[1] / "fixtures" / "materials"
COURSE = "CS 4780"  # in the kept schedule of tests.fakes.session


def syllabus(*, injected: bool = False) -> bytes:
    name = "cs3780-syllabus-injected.pdf" if injected else "cs3780-syllabus.pdf"
    return (FOLDER / name).read_bytes()


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def vector(text: str) -> list[float]:
    """Texts that share words point the same way."""
    values = [0.0] * embeddings.DIMENSIONS
    for word in words(text):
        values[sum(map(ord, word)) % len(values)] += 1
    size = math.sqrt(sum(v * v for v in values)) or 1
    return [v / size for v in values]


def document(document_id="doc-1", course_id=COURSE, filename="cs3780-syllabus.pdf", **fields):
    return DocumentMeta(
        document_id=document_id, course_id=course_id, filename=filename, page_count=6,
        uploaded_at=datetime(2026, 9, 1, tzinfo=UTC), **fields,
    )  # fmt: skip


def chunk(text, number=1, *, meta=None, heading="Schedule", pages="5") -> Chunk:
    meta = meta or document()
    return Chunk(
        chunk_id=f"{meta.document_id}-p{pages.split('-')[0]}-{number}", course_id=meta.course_id,
        document_id=meta.document_id, document=meta.filename, heading=heading, pages=pages,
        text=text,
    )  # fmt: skip


class Documents:
    def __init__(self) -> None:
        self.documents: dict[str, tuple[str, DocumentMeta]] = {}
        self.chunks: dict[str, tuple[Chunk, list[float]]] = {}

    def add(self, *texts: str, session: str = SESSION, meta: DocumentMeta | None = None):
        meta = meta or document()
        chunks = [chunk(text, i, meta=meta) for i, text in enumerate(texts, 1)]
        self.insert(session, meta, chunks, [vector(c.text) for c in chunks])
        return meta

    def get(self, session_id, document_id):
        owner, meta = self.documents.get(document_id, (None, None))
        return meta if owner == session_id else None

    def list_documents(self, session_id, course_ids):
        mine = [m for owner, m in self.documents.values() if owner == session_id]
        return sorted(
            (m for m in mine if m.course_id in course_ids),
            key=lambda m: m.uploaded_at,
            reverse=True,
        )

    def insert(self, session_id, document, chunks, vectors):
        if document.document_id in self.documents:
            return False
        self.documents[document.document_id] = (session_id, document)
        self.chunks |= {c.chunk_id: (c, v) for c, v in zip(chunks, vectors, strict=True)}
        return True

    def get_chunks(self, session_id, document_id):
        if not self.get(session_id, document_id):
            return []
        return [c for c, _ in self.chunks.values() if c.document_id == document_id]

    def chunks_by_id(self, session_id, chunk_ids):
        wanted = set(chunk_ids)
        return {
            i: c for i, (c, _) in self.chunks.items()
            if i in wanted and self.get(session_id, c.document_id)
        }  # fmt: skip

    def _searchable(self, session_id, course_ids, document_ids):
        return [
            (c, v) for c, v in self.chunks.values()
            if self.get(session_id, c.document_id) and c.course_id in course_ids
            and (not document_ids or c.document_id in document_ids)
        ]  # fmt: skip

    def fts_search(self, session_id, query, course_ids, document_ids, limit):
        terms = {w.lower() for w in query.split(" OR ")}
        scored = [
            (-len(terms & words(f"{c.heading} {c.text}")), c.chunk_id, c)
            for c, _ in self._searchable(session_id, course_ids, document_ids)
        ]
        return [c for score, _, c in sorted(scored, key=lambda s: s[:2]) if score][:limit]

    def vector_search(self, session_id, query, course_ids, document_ids, limit):
        scored = [
            (-sum(a * b for a, b in zip(v, query, strict=True)), c.chunk_id, c)
            for c, v in self._searchable(session_id, course_ids, document_ids)
        ]
        return [c for *_, c in sorted(scored, key=lambda s: s[:2])][:limit]

    def install(self, patch: pytest.MonkeyPatch) -> None:
        for name in (
            "get", "list_documents", "insert", "get_chunks", "chunks_by_id", "fts_search",
            "vector_search",
        ):  # fmt: skip
            patch.setattr(documents_repo, name, getattr(self, name))


class Events:
    """Deadlines, audit records and overrides. Needs the fake documents for the extraction mark."""

    def __init__(self, documents: Documents) -> None:
        self.documents = documents
        self.events: dict[str, tuple[str, CandidateEvent]] = {}
        self.records: list[EventAudit] = []
        self.overrides: dict[tuple[str, str], date] = {}

    def add(self, *events: CandidateEvent, session: str = SESSION) -> None:
        self.events |= {e.event_id: (session, e) for e in events}

    def get(self, session_id, event_id):
        owner, event = self.events.get(event_id, (None, None))
        return event if owner == session_id else None

    def for_courses(self, session_id, course_ids, *, removed=False):
        mine = [e for owner, e in self.events.values() if owner == session_id]
        return sorted(
            (
                e
                for e in mine
                if e.course_id in course_ids and (e.status is EventStatus.REMOVED) == removed
            ),
            key=events_repo._reading_order,
        )

    def removed_for_courses(self, session_id, course_ids):
        return self.for_courses(session_id, course_ids, removed=True)

    def insert(self, session_id, event):
        assert event.event_id not in self.events
        self.add(event, session=session_id)

    def _apply(self, session_id, changes):
        changes = list(changes)
        for c in changes:
            if self.get(session_id, c.before.event_id) != c.before:
                raise StaleEventError(c.before.event_id)
        for c in changes:
            self.add(c.after, session=session_id)
            self.records.append(
                EventAudit(
                    id=len(self.records) + 1, event_id=c.before.event_id, at=datetime.now(UTC),
                    before=events_repo._audited(c.before),
                    after=events_repo._audited(c.after) | c.note,
                )
            )  # fmt: skip

    def save(self, session_id, changes, delete=()):
        self._apply(session_id, changes)
        for event_id in delete:
            del self.events[event_id]

    def store_extraction(self, session_id, document_id, events, changes):
        document = self.documents.get(session_id, document_id)
        if document is None or document.deadlines_extracted:
            return False
        self._apply(session_id, changes)
        self.add(*events, session=session_id)
        done = document.model_copy(update={"deadlines_extracted": True})
        self.documents.documents[document_id] = (session_id, done)
        return True

    def audit(self, session_id, event_id):
        return [
            r for r in self.records if r.event_id == event_id and self.get(session_id, event_id)
        ]

    def get_override(self, session_id, course_id):
        return self.overrides.get((session_id, course_id))

    def set_override(self, session_id, course_id, anchor, changes):
        self._apply(session_id, changes)
        self.overrides[session_id, course_id] = anchor

    def install(self, patch: pytest.MonkeyPatch) -> None:
        for name in (
            "get", "for_courses", "removed_for_courses", "insert", "save", "store_extraction",
            "audit", "get_override", "set_override",
        ):  # fmt: skip
            patch.setattr(events_repo, name, getattr(self, name))


def install_empty(patch: pytest.MonkeyPatch) -> None:
    """Nothing uploaded, for programs that run without a database."""
    documents = Documents()
    documents.install(patch)
    Events(documents).install(patch)


def install_embeddings(patch: pytest.MonkeyPatch) -> None:
    patch.setattr(embeddings, "count_tokens", lambda texts: [len(t.split()) for t in texts])
    patch.setattr(embeddings, "embed_passages", lambda texts: [vector(t) for t in texts])
    patch.setattr(embeddings, "embed_query", vector)
