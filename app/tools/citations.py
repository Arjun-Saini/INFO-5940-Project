"""Citation validation (CV-1). Security-critical: it decides which answers are shown as verified.

A date, time or number in an answer must be in a passage cited in the same sentence (BR-17). This
catches invented values. It cannot tell whether a sentence uses a true value correctly, which is
why the student can open every citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.models.materials import CitationCheck, DraftAnswer, Passage
from app.tools import dates

_LABEL = re.compile(r"\[(C\d+)\]")
_COURSE = re.compile(r"\b[A-Z]{2,6}\s?\d{4}\b")
_NAMED = re.compile(
    r"\b(?:hw|homeworks?|assignments?|problem sets?|psets?|ps|prelims?|midterms?|exams?"
    r"|quiz(?:zes)?|projects?|labs?)\s*#?\d+(?:\s*(?:,|and|&|-|–)\s*\d+\b(?!\s*%))*",
    re.I,
)
_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
_VALUE = rf"\d+(?:,\d{{3}})*(?:\.\d+)?|\b(?:{'|'.join(_WORDS)})\b"
_PERCENT = re.compile(rf"(?<![\w.])({_VALUE})\s*(?:%|percent\b)", re.I)
_NUMBER = re.compile(rf"(?<![\w.])({_VALUE})(?![\w%])", re.I)
_LIST_MARKER = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+", re.M)
_NOT_FOUND = re.compile(
    r"\b(?:(?:could|did|do|does)(?:n't| not)|can(?:'t|not| not)|unable to|no)\b"
    r"[^.]{0,60}\b(?:find|found|mention|say|state|specify|include|list|contain|give|provide"
    r"|information|details)",
    re.I,
)

NO_CITATION = "Cite the passage that each fact comes from, such as [C1]"


@dataclass
class Facts:
    """The checkable values in a text, each with how it was written."""

    values: dict[tuple[str, object], str] = field(default_factory=dict)
    days: list[tuple[dates.CalendarDay, str]] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.values or self.days)

    def missing_from(self, others: list[Facts]) -> list[str]:
        known = {key for other in others for key in other.values}
        missing = [text for key, text in self.values.items() if key not in known]
        for day, text in self.days:
            if not any(_same_day(day, theirs) for other in others for theirs, _ in other.days):
                missing.append(text)
        return missing


def _same_day(a: dates.CalendarDay, b: dates.CalendarDay) -> bool:
    years = {a.year, b.year} - {None}
    return (a.month, a.day) == (b.month, b.day) and len(years) < 2


def _number(text: str) -> Decimal:
    word = text.lower()
    return Decimal(_WORDS.index(word) + 1 if word in _WORDS else word.replace(",", "")).normalize()


def find_facts(text: str) -> Facts:
    """Dates, times, weeks, percentages and numbers. Names such as "HW3" do not count."""
    found = Facts()

    def blank(spans: list[tuple[int, int]]) -> None:
        nonlocal text
        for start, end in spans:
            text = text[:start] + " " * (end - start) + text[end:]

    for pattern in (_LABEL, _COURSE, _LIST_MARKER, _NAMED):
        blank([m.span() for m in pattern.finditer(text)])
    weeks = dates.find_week_days(text)
    for w in weeks:
        wording = text[w.start : w.end]
        found.values[("week", w.week)] = wording
        if w.weekday is not None:
            found.values[("day of week", (w.week, w.weekday))] = wording
    blank([(w.start, w.end) for w in weeks])
    days = dates.find_calendar_days(text)
    found.days = [(d, text[d.start : d.end]) for d in days]
    blank([(d.start, d.end) for d in days])
    clocks = dates.find_times(text)
    for c in clocks:
        found.values[("time", c.at)] = text[c.start : c.end]
    blank([(c.start, c.end) for c in clocks])
    for kind, pattern in (("percent", _PERCENT), ("number", _NUMBER)):
        matches = list(pattern.finditer(text))
        for m in matches:
            found.values[(kind, _number(m[1]))] = m[0]
        blank([m.span() for m in matches])
    return found


def sentences(text: str) -> list[str]:
    """Each with its citations, also when they come after the full stop."""
    text = _LIST_MARKER.sub("", text)
    text = re.sub(r"\b([ap])\.\s?m\.", lambda m: f"{m[1].upper()}M", text, flags=re.I)
    text = re.sub(r"([.!?])((?:\s*\[C\d+\])+)", r"\2\1", text)
    parts = re.split(r"\n+|(?<=[.!?])\s+(?=[\"'“(*]*[A-Z])", text)
    return [part for part in parts if part.strip()]


def says_not_found(text: str) -> bool:
    return bool(_NOT_FOUND.search(text.replace("’", "'")))


def validate(answer: DraftAnswer, evidence: list[Passage]) -> CitationCheck:
    """Check cited labels, quoted dates and numbers against the evidence (FR-MAT-07)."""
    passages = {p.label: find_facts(f"{p.chunk.heading or ''}\n{p.chunk.text}") for p in evidence}
    problems = [f"[{c}] is not one of the passages" for c in answer.cited if c not in passages]
    if not answer.cited and not says_not_found(answer.text):
        problems.append(NO_CITATION)
    for sentence in sentences(answer.text):
        cited = [label for label in _LABEL.findall(sentence) if label in passages]
        facts = find_facts(sentence)
        # "one" is nearly always a pronoun in an answer (G2).
        facts.values = {k: v for k, v in facts.values.items() if v.lower() != "one"}
        if not facts:
            continue
        if not cited:
            problems.append(f'Add a citation inside this sentence: "{sentence.strip()}"')
            continue
        problems += [
            f'"{wording.strip()}" is not in the passage you cited'
            for wording in facts.missing_from([passages[label] for label in cited])
        ]
    return CitationCheck(valid=not problems, problems=list(dict.fromkeys(problems)))
