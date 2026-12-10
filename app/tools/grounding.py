"""Is a limit the model extracted one the student asked for? (BR-08)

Small models fill in optional limits nobody mentioned, such as "nothing after 23:59". Each would
become a hard constraint on the schedule, so every one must be supported by the student's words.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import time

from app.models.courses import DAYS, normalize_day

_DAY = re.compile(r"\b(mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:days?)?\b", re.I)
_TIME_LIMIT = re.compile(
    r"\b(before|after|until|till|by|past|earl(?:y|ier|iest)|late(?:r|st)?|start\w*|begin\w*|end\w*"
    r"|finish\w*|done|mornings?|afternoons?|evenings?|nights?|noon)\b",
    re.I,
)
_NO_CLOCK = re.compile(
    r"\b(early|earlier|late|later|mornings?|afternoons?|evenings?|nights?|noon)\b", re.I
)
_WORKLOAD = re.compile(
    r"\b(light\w*|heav\w*|eas(?:y|ier|iest)|work\w*|busy|relax\w*|stress\w*|hard\w*|tough\w*)\b",
    re.I,
)


def stated_days(values: Sequence[str], text: str) -> list[str]:
    """The valid days among `values` that the student named."""
    named = {normalize_day(day) for day in _DAY.findall(text)}
    if re.search(r"\bweekends?\b", text, re.I):
        named |= {"Sat", "Sun"}
    days = (str(normalize_day(value)) for value in values)
    return [day for day in dict.fromkeys(days) if day in DAYS and day in named]


def stated_time(value: time | None, text: str) -> time | None:
    """`value` if the student set a time limit that could be it."""
    if value is None or not 6 <= value.hour < 23 or not _TIME_LIMIT.search(text):
        return None
    hours = {int(hour) % 12 for hour in re.findall(r"\b(\d{1,2})(?::\d{2})?\s*(?:[ap]m)?\b", text)}
    return value if value.hour % 12 in hours or _NO_CLOCK.search(text) else None


def stated_credits(text: str) -> set[float]:
    """Numbers that could be credit limits. "2 ML electives" is a count, not a limit."""
    if "credit" not in text.lower():
        return set()
    return {n for n in map(float, re.findall(r"\d+(?:\.\d+)?", text)) if 1 <= n <= 30}


def mentions_workload(text: str) -> bool:
    return bool(_WORKLOAD.search(text))


def mentions(constraint: str, text: str) -> bool:
    """Does the message touch this kind of limit, so that dropping it could be what they want?"""
    if constraint in ("no_days", "free_days"):
        return bool(_DAY.search(text) or re.search(r"\b(days?|weekends?)\b", text, re.I))
    if constraint in ("earliest_start", "latest_end"):
        return bool(_TIME_LIMIT.search(text))
    return mentions_workload(text) or "credit" in text.lower()
