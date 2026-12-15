"""Uploaded documents and their chunks. Every query is limited to one session."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from app.db.connection import get_conn
from app.models.materials import Chunk, DocumentMeta

_DOCUMENT = """
SELECT document_id, course_id, filename, page_count, uploaded_at,
       deadlines_extracted_at IS NOT NULL AS deadlines_extracted
FROM documents
WHERE session_id = %(session)s
"""

_CHUNK = """
SELECT c.chunk_id, d.course_id, c.document_id, d.filename AS document, c.heading, c.text,
       CASE WHEN c.page_start = c.page_end THEN c.page_start::text
            ELSE c.page_start || '-' || c.page_end END AS pages
FROM chunks c JOIN documents d USING (document_id)
WHERE d.session_id = %(session)s
"""

_FILTERS = """
AND d.course_id = ANY(%(courses)s)
AND (cardinality(%(documents)s::text[]) = 0 OR d.document_id = ANY(%(documents)s))
"""


def get(session_id: str, document_id: str) -> DocumentMeta | None:
    with get_conn() as conn:
        row = conn.execute(
            _DOCUMENT + "AND document_id = %(document)s",
            {"session": session_id, "document": document_id},
        ).fetchone()
    return DocumentMeta.model_validate(row) if row else None


def list_documents(session_id: str, course_ids: Sequence[str]) -> list[DocumentMeta]:
    with get_conn() as conn:
        rows = conn.execute(
            _DOCUMENT + "AND course_id = ANY(%(courses)s) ORDER BY uploaded_at DESC, document_id",
            {"session": session_id, "courses": list(course_ids)},
        ).fetchall()
    return [DocumentMeta.model_validate(row) for row in rows]


def _vector(values: Iterable[float]) -> str:
    return "[" + ",".join(map(str, values)) + "]"


def insert(
    session_id: str,
    document: DocumentMeta,
    chunks: Sequence[Chunk],
    vectors: Sequence[Sequence[float]],
) -> bool:
    """Store a document with all its chunks, or nothing (BR-11). False if it is already there."""
    with get_conn() as conn:
        added = conn.execute(
            "INSERT INTO documents (document_id, session_id, course_id, filename, page_count, "
            "uploaded_at) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (
                document.document_id, session_id, document.course_id, document.filename,
                document.page_count, document.uploaded_at,
            ),
        ).rowcount  # fmt: skip
        if not added:
            return False
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO chunks (chunk_id, document_id, heading, page_start, page_end, text, "
                "embedding) VALUES (%s, %s, %s, %s, %s, %s, %s::public.vector)",
                [
                    (
                        c.chunk_id, c.document_id, c.heading, int(c.pages.split("-")[0]),
                        int(c.pages.split("-")[-1]), c.text, _vector(vector),
                    )
                    for c, vector in zip(chunks, vectors, strict=True)
                ],
            )  # fmt: skip
    return True


def _chunks(query: str, params: dict[str, Any]) -> list[Chunk]:
    with get_conn() as conn:
        return [Chunk.model_validate(row) for row in conn.execute(query, params)]


def get_chunks(session_id: str, document_id: str) -> list[Chunk]:
    """A document's chunks in reading order."""
    found = _chunks(
        _CHUNK + "AND c.document_id = %(document)s",
        {"session": session_id, "document": document_id},
    )
    return sorted(found, key=lambda c: int(c.chunk_id.rpartition("-")[2]))


def chunks_by_id(session_id: str, chunk_ids: Iterable[str]) -> dict[str, Chunk]:
    found = _chunks(
        _CHUNK + "AND c.chunk_id = ANY(%(chunks)s)",
        {"session": session_id, "chunks": list(chunk_ids)},
    )
    return {c.chunk_id: c for c in found}


def fts_search(
    session_id: str, query: str, course_ids: Sequence[str], document_ids: Sequence[str], limit: int
) -> list[Chunk]:
    """`query` is in websearch syntax."""
    return _chunks(
        _CHUNK
        + _FILTERS
        + """
        AND c.search @@ websearch_to_tsquery('english', %(query)s)
        ORDER BY ts_rank_cd(c.search, websearch_to_tsquery('english', %(query)s)) DESC, c.chunk_id
        LIMIT %(limit)s
        """,
        {
            "session": session_id, "query": query, "courses": list(course_ids),
            "documents": list(document_ids), "limit": limit,
        },
    )  # fmt: skip


def vector_search(
    session_id: str,
    vector: Sequence[float],
    course_ids: Sequence[str],
    document_ids: Sequence[str],
    limit: int,
) -> list[Chunk]:
    return _chunks(
        _CHUNK
        + _FILTERS
        + """
        ORDER BY c.embedding OPERATOR(public.<=>) %(vector)s::public.vector, c.chunk_id
        LIMIT %(limit)s
        """,
        {
            "session": session_id, "vector": _vector(vector), "courses": list(course_ids),
            "documents": list(document_ids), "limit": limit,
        },
    )  # fmt: skip
