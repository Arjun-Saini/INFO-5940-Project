"""Dates in course documents (DT-1): finding them, and turning wording into a date.

Nothing here guesses. Wording that could mean two things gives no date, or a date without a time.
Both the citation check and deadline extraction read dates through this module, so they agree.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models.derived import TermInfo
from app.models.events import AnchorSource, ParsedWording, ResolvedDate

NEW_YORK = ZoneInfo("America/New_York")
MAX_WEEK = 20

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip

_WEEKDAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\b\.?"
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
)
_HALF = r"[ap]\.?\s?m\b\.?"
_DASH = r"\s*(?:-|–|—|to)\s*"

_RANGE = re.compile(
    rf"\b(\d{{1,2}})(?::(\d{{2}}))?{_DASH}(\d{{1,2}})(?::(\d{{2}}))?\s*({_HALF})", re.I
)
_CLOCK = re.compile(rf"\b(\d{{1,2}})(?::(\d{{2}}))?\s*({_HALF})", re.I)
# Without AM or PM, only a time that cannot be in the other half of the day.
_CLOCK_24 = re.compile(r"(?<![\d:.])(0\d|1[3-9]|2[0-3]):([0-5]\d)(?![\d:])")
_BARE_CLOCK = re.compile(r"(?<![\d:.])\d{1,2}:[0-5]\d(?![\d:])")
_MONTH_DAY = re.compile(
    rf"\b({_MONTH})\s*(\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)(?:,?\s+(20\d{{2}})\b)?", re.I
)
_SLASH = re.compile(r"(?<![\d/.])(\d{1,2})/(\d{1,2})(?:/(20\d{2}|\d{2}))?(?![\d/%])")
_DAY_OF_WEEK_N = re.compile(
    rf"\b({_WEEKDAY}),?\s*(?:of|in|,)?\s*(?:week|wk)\.?\s*(\d{{1,2}})\b", re.I
)
_WEEK_N_DAY = re.compile(rf"\b(?:week|wk)\.?\s*(\d{{1,2}})\b[\s,:(]*(?:on\s+)?({_WEEKDAY})", re.I)
_WEEK_N = re.compile(r"\b(?:week|wk)\.?\s*(\d{1,2})\b", re.I)
_TBD = re.compile(r"\b(?:tbd|tba|to be (?:announced|determined|decided))\b", re.I)
_DUE = re.compile(r"\b(?:due|deadline)\b", re.I)
_ANY_WEEKDAY = re.compile(rf"\b{_WEEKDAY}", re.I)


@dataclass(frozen=True)
class Found:
    """Something found in a text, and where."""

    start: int
    end: int


@dataclass(frozen=True)
class Clock(Found):
    at: time


@dataclass(frozen=True)
class CalendarDay(Found):
    month: int
    day: int
    year: int | None


@dataclass(frozen=True)
class WeekDay(Found):
    week: int
    weekday: int | None  # None for "Week 6" alone


@dataclass(frozen=True)
class Anchor:
    """The date whose week is Week 1."""

    day: date
    source: AnchorSource


# --- Finding


def _clock(hour: str, minute: str | None, half: str) -> time | None:
    h, m = int(hour), int(minute or 0)
    if not 1 <= h <= 12 or m > 59:
        return None
    return time(h % 12 + (12 if half.lower().startswith("p") else 0), m)


def find_times(text: str) -> list[Clock]:
    """Times in order. A range gives its start and its end."""
    found: list[Clock] = []
    taken: list[tuple[int, int]] = []

    def free(span: tuple[int, int]) -> bool:
        return not any(a < span[1] and span[0] < b for a, b in taken)

    for m in _RANGE.finditer(text):
        end = _clock(m[3], m[4], m[5])
        if not end:
            continue
        # "7:30-9:00 PM" starts in the evening, but "11:00-1:00 PM" in the morning.
        options = [t for half in "ap" if (t := _clock(m[1], m[2], half)) and t < end]
        taken.append(m.span())
        if options:
            found.append(Clock(m.start(), m.end(), max(options)))
        found.append(Clock(m.start(), m.end(), end))
    for m in _CLOCK.finditer(text):
        if free(m.span()) and (at := _clock(m[1], m[2], m[3])):
            taken.append(m.span())
            found.append(Clock(*m.span(), at))
    found += [
        Clock(*m.span(), time(int(m[1]), int(m[2])))
        for m in _CLOCK_24.finditer(text)
        if free(m.span())
    ]
    return sorted(found, key=lambda c: (c.start, c.at))


def has_unclear_time(text: str) -> bool:
    """A clock time such as "7:30" that does not say which half of the day it means."""
    known = find_times(text)
    return any(
        not any(c.start < m.end() and m.start() < c.end for c in known)
        for m in _BARE_CLOCK.finditer(text)
    )


def _month_number(name: str) -> int:
    return next(i for i, month in enumerate(_MONTHS, 1) if month.startswith(name.lower()[:3]))


def _is_real(month: int, day: int) -> bool:
    try:
        date(2024, month, day)  # a leap year
    except ValueError:
        return False
    return True


def find_calendar_days(text: str) -> list[CalendarDay]:
    found = [
        CalendarDay(*m.span(), _month_number(m[1]), int(m[2]), int(m[3]) if m[3] else None)
        for m in _MONTH_DAY.finditer(text)
    ]
    for m in _SLASH.finditer(text):
        year = int(m[3]) + (2000 if len(m[3]) == 2 else 0) if m[3] else None
        found.append(CalendarDay(*m.span(), int(m[1]), int(m[2]), year))
    return sorted((d for d in found if _is_real(d.month, d.day)), key=lambda d: d.start)


def _weekday_number(name: str) -> int:
    return next(i for i, day in enumerate(_WEEKDAYS) if day.startswith(name.lower()[:3]))


def find_week_days(text: str) -> list[WeekDay]:
    """ "Friday of Week 6", "Week 6, Friday", and "Week 6" alone."""
    found = [
        WeekDay(*m.span(), int(m[2]), _weekday_number(m[1])) for m in _DAY_OF_WEEK_N.finditer(text)
    ]
    for m in _WEEK_N_DAY.finditer(text):
        if not any(w.start < m.end() and m.start() < w.end for w in found):
            found.append(WeekDay(*m.span(), int(m[1]), _weekday_number(m[2])))
    for m in _WEEK_N.finditer(text):
        if not any(w.start <= m.start() and m.end() <= w.end for w in found):
            found.append(WeekDay(*m.span(), int(m[1]), None))
    return sorted(found, key=lambda w: w.start)


def count_date_phrases(text: str) -> int:
    """How many signs of a deadline a text has (BR-21)."""
    return (
        len(find_calendar_days(text))
        + len(find_week_days(text))
        + sum(len(p.findall(text)) for p in (_TBD, _DUE, _ANY_WEEKDAY))
    )


def looks_like_a_date(text: str) -> bool:
    """True for a line that must stay in the text instead of becoming a heading (BR-06)."""
    return bool(
        find_calendar_days(text)
        or find_week_days(text)
        or find_times(text)
        or _TBD.search(text)
        or _DUE.search(text)
    )


# --- Reading one wording


def parse_wording(wording: str) -> ParsedWording:
    """What a deadline's wording says. Two different dates make it unknown (BR-23)."""
    clocks = {c.at for c in find_times(wording)}
    # A range is when an exam runs, so its start is the time that matters.
    at = min(clocks) if clocks and (len(clocks) == 1 or _RANGE.search(wording)) else None
    weeks = {(w.week, w.weekday) for w in find_week_days(wording)}
    days = {(d.year, d.month, d.day) for d in find_calendar_days(wording)}

    if days:
        if len(days) == 1:
            ((year, month, day),) = days
            return ParsedWording(kind="absolute", year=year, month=month, day=day, at=at)
    elif weeks:
        if len(weeks) == 1:
            ((week, weekday),) = weeks
            return ParsedWording(kind="relative", week=week, weekday=weekday, at=at)
    elif _TBD.search(wording):
        return ParsedWording(kind="tbd")
    return ParsedWording(kind="unknown")


# --- Resolving


def choose_anchor(override: date | None, term: TermInfo | None) -> Anchor | None:
    """The course's override, else TERM_START, else the date derived from the lectures (DEC-06)."""
    if override:
        return Anchor(override, "override")
    if term:
        return Anchor(term.anchor, "term_start" if term.anchor_source == "override" else "derived")
    return None


def day_of_week_n(anchor: date, week: int, weekday: int) -> date:
    """Weeks run Monday to Sunday, and Week 1 contains the anchor (DEC-25)."""
    first_monday = anchor - timedelta(days=anchor.weekday())
    return first_monday + timedelta(weeks=week - 1, days=weekday)


def resolve(parsed: ParsedWording, anchor: Anchor | None, term_year: int) -> ResolvedDate:
    """No value means that the student has to supply the date."""
    source: AnchorSource | None = None
    if parsed.kind == "absolute" and parsed.month and parsed.day:
        try:
            day = date(parsed.year or term_year, parsed.month, parsed.day)
        except ValueError:  # February 29
            return ResolvedDate()
    elif (
        parsed.kind == "relative"
        and anchor
        and parsed.weekday is not None
        and 1 <= (parsed.week or 0) <= MAX_WEEK
    ):
        day = day_of_week_n(anchor.day, parsed.week or 0, parsed.weekday)
        source = anchor.source
    else:
        return ResolvedDate()
    if parsed.at is None:
        return ResolvedDate(value=day, all_day=True, anchor_source=source)
    moment = datetime.combine(day, parsed.at, tzinfo=NEW_YORK)
    return ResolvedDate(value=moment, anchor_source=source)


def term_year(term: str) -> int:
    """'FA26' is 2026."""
    return 2000 + int(term[-2:])


def describe(value: datetime | date) -> str:
    """'Friday, October 2, 2026, 11:59 PM ET', without the time for an all-day date."""
    local = value.astimezone(NEW_YORK) if isinstance(value, datetime) else value
    text = f"{local:%A}, {local:%B} {local.day}, {local.year}"
    if isinstance(local, datetime):
        text += f", {local.hour % 12 or 12}:{local:%M %p} ET"
    return text
