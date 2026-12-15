"""The document pipeline (SV-3): a checked PDF becomes searchable chunks. No model is called.

Everything is computed before anything is stored, and stored in one transaction (BR-11).
"""

from __future__ import annotations

import hashlib
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pymupdf

from app import embeddings
from app.db import documents_repo
from app.errors import UploadRejected
from app.models.materials import Chunk, DocumentMeta, ValidatedPdf
from app.tools import dates
from app.tools.uploads import TOO_LONG, UNREADABLE

MAX_CHUNK_TOKENS = 500  # with the heading, so that the model's 512 are never exceeded (D10)
MAX_CHUNKS = 500
EXTRACTION_LIMIT_S = 30.0
MAX_HEADING_CHARS = 80
HEADING_SIZE_RATIO = 1.15
EDGE = 0.12  # headers and footers are in the top or bottom 12% of a page

NO_TEXT = "Scanned or image-only PDFs aren't supported."

_LABELS = {
    "course description", "overview", "prerequisites", "grading", "late policy", "late work",
    "slip days", "schedule", "course schedule", "calendar", "assignments", "homework", "exams",
    "prelims", "final exam", "final project", "projects", "office hours", "staff", "textbook",
    "readings", "academic integrity", "accommodations", "attendance",
}  # fmt: skip
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_BOLD = 1 << 4

CountTokens = Callable[[Sequence[str]], list[int]]


@dataclass(frozen=True)
class Line:
    text: str
    page: int
    size: float = 11.0
    bold: bool = False
    block: int = 0  # lines of one block are one paragraph
    top: float = 0.5  # position on the page, from 0 to 1


@dataclass
class Section:
    heading: str | None
    lines: list[Line] = field(default_factory=list)


@dataclass(frozen=True)
class Piece:
    """Text of one page that is kept together if it fits."""

    text: str
    page: int
    tokens: int


# --- Reading the PDF


def _clean(text: str) -> str:
    """One space between words, and no control characters."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _page_lines(page: Any, number: int) -> list[Line]:
    """The page's lines. Text on one baseline is one line, so a table row stays together."""
    height = page.rect.height or 1
    lines: list[Line] = []
    baseline: float | None = None
    for index, block in enumerate(page.get_text("dict")["blocks"]):
        for raw in block.get("lines", []):
            spans = [s for s in raw["spans"] if s["text"].strip()]
            text = _clean(" ".join(s["text"] for s in raw["spans"]))
            if not text:
                continue
            size = max(s["size"] for s in spans)
            bottom = raw["bbox"][3]
            line = Line(
                text=text,
                page=number,
                size=size,
                bold=all(s["flags"] & _BOLD for s in spans),
                block=index,
                top=raw["bbox"][1] / height,
            )
            if lines and baseline is not None and abs(bottom - baseline) < size * 0.3:
                last = lines[-1]
                line = Line(
                    text=f"{last.text} {text}",
                    page=number,
                    size=max(last.size, size),
                    bold=last.bold and line.bold,
                    block=last.block,
                    top=last.top,
                )
                lines.pop()
            lines.append(line)
            baseline = bottom
    return lines


def read_pages(pdf: ValidatedPdf) -> list[list[Line]]:
    """Text with page numbers. Gives up after 30 seconds, checked between pages."""
    deadline = time.monotonic() + EXTRACTION_LIMIT_S
    pages = []
    try:
        with pymupdf.open(stream=pdf.data, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
            for number, page in enumerate(doc, 1):
                pages.append(_page_lines(page, number))
                if time.monotonic() > deadline:
                    raise UploadRejected(UNREADABLE, "extraction time")
    except UploadRejected:
        raise
    except Exception as exc:  # PyMuPDF raises several unrelated types
        raise UploadRejected(UNREADABLE, f"parser: {type(exc).__name__}") from exc
    if not any(pages):
        raise UploadRejected(NO_TEXT, "no text")
    return pages


def drop_repeated_edges(pages: list[list[Line]]) -> list[list[Line]]:
    """Remove headers, footers and page numbers (BR-05)."""

    def key(line: Line) -> tuple[str, int]:
        own_number = re.sub(rf"(?<!\d){line.page}(?!\d)", "#", line.text, count=1)
        return own_number, round(line.top * 100)

    def at_edge(line: Line) -> bool:
        return line.top < EDGE or line.top > 1 - EDGE

    seen = Counter(k for page in pages for k in {key(line) for line in page if at_edge(line)})
    enough = max(2, (len(pages) + 1) // 2)
    return [
        [line for line in page if not (at_edge(line) and seen[key(line)] >= enough)]
        for page in pages
    ]


# --- Sections


def _is_heading(line: Line, usual_size: float, alone: bool) -> bool:
    text = line.text
    if len(text) > MAX_HEADING_CHARS or text.endswith(".") or dates.looks_like_a_date(text):
        return False
    if not any(c.isalpha() for c in text):
        return False
    label = re.sub(r"^[\dIVX]+[.)]\s*", "", text).rstrip(":").strip().lower()
    return label in _LABELS or line.size >= usual_size * HEADING_SIZE_RATIO or (line.bold and alone)


def find_sections(pages: list[list[Line]]) -> list[Section]:
    """Split at headings. Text before the first one has no heading (BR-07)."""
    sections = [Section(None)]
    for page in pages:
        sizes: Counter[float] = Counter()
        for line in page:
            sizes[round(line.size, 1)] += len(line.text)
        usual = sizes.most_common(1)[0][0] if sizes else 0.0
        in_block = Counter(line.block for line in page)
        for line in page:
            if _is_heading(line, usual, alone=in_block[line.block] == 1):
                sections.append(Section(line.text, [line]))
            else:
                sections[-1].lines.append(line)
    # A section starts with its heading line. It is dropped if there is text below it.
    for section in sections:
        if section.heading and len(section.lines) > 1:
            section.lines.pop(0)
    return [s for s in sections if s.lines]


# --- Chunks


def _split(text: str, limit: int, count: CountTokens) -> list[str]:
    """Split text that is too long at sentence ends, then between words."""
    pieces: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        if count([sentence])[0] <= limit:
            pieces.append(sentence)
            continue
        words = sentence.split()
        current: list[str] = []
        used = 0
        for word, size in zip(words, count(words), strict=True):
            if current and used + size > limit:
                pieces.append(" ".join(current))
                current, used = [], 0
            current.append(word)
            used += size
        pieces.append(" ".join(current))
    return pieces


def _paragraphs(lines: Iterable[Line]) -> list[tuple[str, int]]:
    """(text, page) for each block. Its lines stay on separate lines."""
    groups: list[tuple[tuple[int, int], list[str]]] = []
    for line in lines:
        key = (line.page, line.block)
        if groups and groups[-1][0] == key:
            groups[-1][1].append(line.text)
        else:
            groups.append((key, [line.text]))
    return [("\n".join(texts), key[0]) for key, texts in groups]


def chunk(
    sections: Sequence[Section], document: DocumentMeta, count: CountTokens | None = None
) -> list[Chunk]:
    """At most 500 tokens each, with the heading (BR-08). Every word is kept, in order."""
    count = count or embeddings.count_tokens
    chunks: list[Chunk] = []

    def add(heading: str | None, pieces: list[Piece]) -> None:
        first, last = pieces[0].page, pieces[-1].page
        chunks.append(
            Chunk(
                chunk_id=f"{document.document_id}-p{first}-{len(chunks) + 1}",
                course_id=document.course_id,
                document_id=document.document_id,
                document=document.filename,
                heading=heading,
                pages=str(first) if first == last else f"{first}-{last}",
                text="\n".join(p.text for p in pieces),
            )
        )

    for section in sections:
        limit = MAX_CHUNK_TOKENS - (count([section.heading])[0] if section.heading else 0)
        paragraphs = _paragraphs(section.lines)
        pieces: list[Piece] = []
        for (text, page), tokens in zip(
            paragraphs, count([text for text, _ in paragraphs]), strict=True
        ):
            parts = [text] if tokens <= limit else _split(text, limit, count)
            pieces += [
                Piece(part, page, size) for part, size in zip(parts, count(parts), strict=True)
            ]
        current: list[Piece] = []
        for piece in pieces:
            if current and sum(p.tokens for p in current) + piece.tokens > limit:
                add(section.heading, current)
                current = []
            current.append(piece)
        add(section.heading, current)
    return chunks


# --- The whole pipeline


def document_id(session_id: str, course_id: str, data: bytes) -> str:
    """The same file for the same course and session always gets the same ID (BR-03)."""
    digest = hashlib.sha256(f"{session_id}\0{course_id}\0".encode() + data).hexdigest()
    return f"doc-{digest[:16]}"


def ingest(session_id: str, course_id: str, pdf: ValidatedPdf) -> DocumentMeta:
    """Index a document, or return the one that is already there (BR-04)."""
    identifier = document_id(session_id, course_id, pdf.data)
    if known := documents_repo.get(session_id, identifier):
        return known.model_copy(update={"already_uploaded": True})

    document = DocumentMeta(
        document_id=identifier,
        course_id=course_id,
        filename=pdf.filename,
        page_count=pdf.page_count,
        uploaded_at=datetime.now(UTC),
    )
    chunks = chunk(find_sections(drop_repeated_edges(read_pages(pdf))), document)
    if not chunks:
        raise UploadRejected(NO_TEXT, "no text")
    if len(chunks) > MAX_CHUNKS:
        raise UploadRejected(TOO_LONG, "chunk count")
    vectors = embeddings.embed_passages([f"{c.heading or ''}\n{c.text}".strip() for c in chunks])
    if not documents_repo.insert(session_id, document, chunks, vectors):
        # The same file was uploaded twice at the same moment.
        return document.model_copy(update={"already_uploaded": True})
    return document


def uploaded(session_id: str, course_ids: Sequence[str]) -> list[DocumentMeta]:
    """The session's documents for these courses, newest first."""
    return documents_repo.list_documents(session_id, course_ids)
