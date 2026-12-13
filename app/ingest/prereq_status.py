"""Whether a course's prerequisites are none, text or missing. Python only, no model (DEC-19)."""

from __future__ import annotations

import re
from typing import Literal

from app.models.courses import find_course_ids

# Matched against the whole text, in lower case and without the final period.
NO_PREREQ_PATTERNS = (r"none", r"n/?a", r"no prerequisites?", r"no prerequisites? required")


def join(prereq: str | None, coreq: str | None) -> str | None:
    """The catalog lists corequisites separately. Labeled here, so the gate sees them (DEC-29)."""
    if not (coreq or "").strip():
        return prereq
    return "\n".join(filter(None, [(prereq or "").strip(), f"Corequisites: {coreq}"]))


def classify(text: str | None) -> Literal["none", "text", "missing"]:
    if text is None:
        return "missing"
    plain = " ".join(text.lower().split()).rstrip(".")
    if find_course_ids(text):
        return "text"
    if not plain or any(re.fullmatch(p, plain) for p in NO_PREREQ_PATTERNS):
        return "none"
    return "text"
