"""search_materials (T-5): full-text and vector search, fused."""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, Field

from app import embeddings
from app.db import documents_repo
from app.models.agent import AgentContext, ToolFailure, ToolInput
from app.models.courses import CourseId
from app.models.materials import Chunk, Passage
from app.tools import ownership

# Starting settings, to be tuned on development examples and then frozen (FR-MAT-04).
PER_METHOD = 20
RRF_K = 60
TOP_PASSAGES = 5


class SearchMaterialsInput(ToolInput):
    queries: list[str] = Field(min_length=1, max_length=5, description="One to five searches.")
    course_ids: list[CourseId] = Field(
        default_factory=list, max_length=10, description="Leave empty to search every course."
    )
    document_ids: list[str] = Field(default_factory=list, max_length=10)


class SearchMaterialsOutput(BaseModel):
    passages: list[Passage] = Field(max_length=5)


def fuse(rankings: Sequence[Sequence[str]]) -> list[str]:
    """Reciprocal rank fusion: the best chunk IDs over all rankings, best first (BR-15)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return sorted(scores, key=lambda c: (-scores[c], c))[:TOP_PASSAGES]


def _any_word(query: str) -> str:
    """Websearch syntax for a passage with any of these words. Requiring all of them would miss
    passages that do not repeat the course code (G4)."""
    words = re.findall(r"[^\W_]+", query.lower())
    return " OR ".join(w for w in dict.fromkeys(words) if w != "or")


def retrieve(
    queries: list[str], course_ids: list[str], document_ids: list[str], session_id: str
) -> SearchMaterialsOutput:
    """Hybrid search (README section 4): the top five passages, best first."""
    if not documents_repo.list_documents(session_id, course_ids):
        return SearchMaterialsOutput(passages=[])
    found: dict[str, Chunk] = {}
    rankings: list[list[str]] = []
    for query in queries:
        by_words = documents_repo.fts_search(
            session_id, _any_word(query), course_ids, document_ids, PER_METHOD
        )
        by_meaning = documents_repo.vector_search(
            session_id, embeddings.embed_query(query), course_ids, document_ids, PER_METHOD
        )
        for ranking in (by_words, by_meaning):
            found |= {c.chunk_id: c for c in ranking}
            rankings.append([c.chunk_id for c in ranking])
    return SearchMaterialsOutput(
        passages=[
            Passage(label=f"C{number}", chunk=found[chunk_id])
            for number, chunk_id in enumerate(fuse(rankings), 1)
        ]
    )


def search_materials(args: SearchMaterialsInput, ctx: AgentContext) -> SearchMaterialsOutput:
    for course_id in args.course_ids:
        ownership.require_active_course(ctx, course_id)
    for document_id in args.document_ids:
        ownership.require_document(ctx, document_id)
    courses = args.course_ids or ctx.active_course_ids
    output = retrieve(args.queries, courses, args.document_ids, ctx.session_id)
    if not output.passages:
        raise ToolFailure("no_match", "Nothing in the uploaded materials matches.")
    return output
