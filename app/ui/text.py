"""Text that is safe to show (SECURITY-05, plan decision D3).

Replies can hold model, catalog and syllabus text. Only bold text and bullets are kept as
formatting. Everything else is escaped, so no text can add a link, load an image or run HTML.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.models.courses import format_time

NEW_YORK = ZoneInfo("America/New_York")

# Everything that Markdown, math or Streamlit's ":red[...]" codes can start with.
_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:&@^=/\"'])")
# Streamlit turns these into links and icons after it has removed the escapes, so escaping is not
# enough. An invisible character inside them stops it.
_JOINER = "\u2060"
_AFTER_ESCAPES = re.compile(r"(www(?=\.)|:(?=//)|@|:(?=[\w+\-/]+:))", re.IGNORECASE)
_BOLD = re.compile(r"\*\*(?=\S)([^*\n]+?)(?<=\S)\*\*")
_BULLET = re.compile(r"^- ")
# The planner already escapes the catalog text in its replies (planner._plain).
_ESCAPED = re.compile(r"\\([\\`*_\[\]<>!#|])")


def plain(text: str) -> str:
    """One line of text for a Markdown element, shown exactly as written."""
    return _escape(" ".join(text.split()))


def _escape(text: str) -> str:
    return _SPECIAL.sub(r"\\\1", _AFTER_ESCAPES.sub(rf"\1{_JOINER}", text))


def reply(text: str) -> str:
    """A whole reply: lines, bullets and **bold** are kept."""
    blocks = []
    for line in map(str.strip, text.splitlines()):
        bullet = "- " if _BULLET.match(line) else ""
        blocks.append(bullet + _inline(line.removeprefix(bullet)))
    # Two spaces end a line without starting a new paragraph.
    return "  \n".join(blocks)


def _inline(line: str) -> str:
    parts, end = [], 0
    for bold in _BOLD.finditer(line):
        parts += [_outside(line[end : bold.start()]), f"**{_outside(bold[1])}**"]
        end = bold.end()
    return "".join([*parts, _outside(line[end:])])


def _outside(text: str) -> str:
    return _escape(_ESCAPED.sub(r"\1", re.sub(r"\s", " ", text)))


def when(value: datetime | date | None) -> str:
    """A deadline in words, in New York time."""
    if value is None:
        return "No date yet"
    if isinstance(value, datetime):
        value = value.astimezone(NEW_YORK)
    day = f"{value:%a, %b} {value.day}, {value.year}"
    if isinstance(value, datetime):
        return f"{day}, {format_time(value.time())} ET"
    return f"{day}, all day"
