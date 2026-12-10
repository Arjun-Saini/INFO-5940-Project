"""Course-material models."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.models.courses import CourseId


class Chunk(BaseModel):
    chunk_id: str = Field(max_length=100)
    course_id: CourseId
    document_id: str = Field(max_length=100)
    document: str = Field(max_length=300)
    heading: str | None = Field(None, max_length=300)
    pages: str = Field(max_length=20)  # "3" or "3-4"
    text: str = Field(max_length=10_000)


class Passage(BaseModel):
    """A retrieved chunk with the label the model cites, for example 'C1'."""

    label: str = Field(max_length=10)
    chunk: Chunk


class Citation(BaseModel):
    label: str
    chunk_id: str
    document: str
    section: str | None = None
    pages: str
    text: str


class DraftAnswer(BaseModel):
    text: str
    cited: list[str] = Field(default_factory=list)  # labels, in order of first use


class CitationCheck(BaseModel):
    valid: bool
    problems: list[str] = Field(default_factory=list)


class RewrittenQuery(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=5)
    course_filters: list[CourseId] = Field(default_factory=list, max_length=20)
    date_range: tuple[date, date] | None = None
