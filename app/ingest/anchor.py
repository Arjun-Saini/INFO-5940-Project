"""The date Week 1 is counted from (DEC-06)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date

from app.models.courses import Section


def derive(sections: Iterable[Section], override: date | None) -> date | None:
    """The override, else the most common first day of lectures, the earliest on a tie."""
    if override:
        return override
    starts = Counter(s.start_date for s in sections if s.component == "LEC" and s.start_date)
    return min(starts, key=lambda day: (-starts[day], day), default=None)
