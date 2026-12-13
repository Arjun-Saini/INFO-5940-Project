"""Cornell's Class Roster API."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from datetime import time as clock
from typing import Annotated, Any

import httpx
from pydantic import BaseModel, BeforeValidator, Field, ValidationError

from app.ingest.sources.base import CatalogCourse, CatalogExport, SkippedCourse, SourceError
from app.models.courses import DAYS, Meeting, Section, find_course_ids, normalize_day

URL = "https://classes.cornell.edu/api/2.0/search/classes.json"
CAMPUS = "ITH"  # Ithaca. Cornell Tech in New York City is NYCTECH (DEC-33).
TIMEOUT_S = 30.0
TRIES = 3
PAUSE_S = 1.0
MAX_BYTES = 50_000_000
MAX_INVALID_SHARE = 0.1


def _date(value: object) -> object:
    return datetime.strptime(value, "%m/%d/%Y").date() if value and isinstance(value, str) else None


def _time(value: object) -> object:
    return datetime.strptime(value, "%I:%M%p").time() if value and isinstance(value, str) else None


_Date = Annotated[date | None, BeforeValidator(_date)]
_Time = Annotated[clock | None, BeforeValidator(_time)]


# The fields to read. Everything else in the response is dropped here, instructors included.


class _Meeting(BaseModel):
    pattern: str = Field(max_length=20)
    timeStart: _Time
    timeEnd: _Time
    startDt: _Date
    endDt: _Date


class _Section(BaseModel):
    ssrComponent: str
    section: str
    location: str | None
    startDt: _Date
    endDt: _Date
    meetings: list[_Meeting] = Field(max_length=50)


class _Listing(BaseModel):
    subject: str
    catalogNbr: str


class _Group(BaseModel):
    unitsMinimum: float
    unitsMaximum: float
    simpleCombinations: list[_Listing]
    classSections: list[_Section]


class _Class(_Listing):
    titleLong: str
    description: str | None = None
    catalogPrereq: str | None = None
    catalogCoreq: str | None = None
    catalogEnrollmentPriority: str | None = None
    catalogForbiddenOverlaps: str | None = None
    enrollGroups: list[_Group]


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _section(raw: _Section, course_id: str, group: int) -> Section:
    """Meetings at the same time become one with all their days, and the dates cover all of them.
    That can overstate when a section meets, never understate it."""
    days: dict[tuple[clock, clock], set[str]] = {}
    for m in raw.meetings:
        if m.timeStart is None and m.timeEnd is None and not m.pattern:
            continue  # no set time
        if m.timeStart is None or m.timeEnd is None or not m.pattern:
            raise ValueError("A meeting has only some of its days and times.")
        letters = m.pattern.replace("Su", "U")
        days.setdefault((m.timeStart, m.timeEnd), set()).update(
            str(normalize_day(letter)) for letter in letters
        )
    starts = [m.startDt for m in raw.meetings if m.startDt]
    ends = [m.endDt for m in raw.meetings if m.endDt]
    return Section.model_validate(
        {
            "section_id": f"{course_id}-{raw.section}",
            "course_id": course_id,
            "component": raw.ssrComponent,
            "enroll_group": group,
            "meetings": [
                # A day that is not recognized is kept, so that validation rejects the course.
                Meeting(days=sorted(d, key=(*DAYS, *sorted(d)).index), start=start, end=end)
                for (start, end), d in sorted(days.items())
            ],
            "start_date": min(starts, default=raw.startDt),
            "end_date": max(ends, default=raw.endDt),
        }
    )


def _course(raw: _Class) -> CatalogCourse | None:
    """None if no enrollment group is fully on campus."""
    course_id = f"{raw.subject} {raw.catalogNbr}"
    groups = [
        (number, group)
        for number, group in enumerate(raw.enrollGroups, 1)
        if group.classSections and all(s.location == CAMPUS for s in group.classSections)
    ]
    if not groups:
        return None
    sections = [_section(s, course_id, n) for n, group in groups for s in group.classSections]
    if len({s.section_id for s in sections}) < len(sections):
        raise ValueError("Two sections have the same number.")
    twins = {f"{c.subject} {c.catalogNbr}" for _, g in groups for c in g.simpleCombinations}
    overlaps = find_course_ids(raw.catalogForbiddenOverlaps or "")
    return CatalogCourse(
        course_id=course_id,
        title=_clean(raw.titleLong),
        description=_clean(raw.description),
        cross_listings=sorted(twins - {course_id}),
        credits_min=min(g.unitsMinimum for _, g in groups),
        credits_max=max(g.unitsMaximum for _, g in groups),
        prereq_text=None if raw.catalogPrereq is None else _clean(raw.catalogPrereq),
        coreq_text=None if raw.catalogCoreq is None else _clean(raw.catalogCoreq),
        enrollment_note=_clean(raw.catalogEnrollmentPriority),
        forbidden_overlaps=[c for c in overlaps if c != course_id],
        sections=sections,
    )


def _problem(exc: ValueError) -> str:
    """Where it went wrong, without repeating the catalog's content."""
    if isinstance(exc, ValidationError):
        return "invalid: " + ", ".join(
            f"{'.'.join(map(str, e['loc'])) or 'course'} ({e['type']})" for e in exc.errors()[:3]
        )
    return f"invalid: {exc}"


class ClassRosterSource:
    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transport = transport
        self._sleep = sleep

    def fetch(self, term: str, subjects: list[str]) -> CatalogExport:
        courses: dict[str, CatalogCourse] = {}
        skipped: list[SkippedCourse] = []
        total = invalid = 0
        with httpx.Client(
            timeout=TIMEOUT_S, follow_redirects=False, transport=self._transport
        ) as client:
            for i, subject in enumerate(subjects):
                if i:
                    self._sleep(PAUSE_S)
                for item in self._classes(client, term, subject):
                    total += 1
                    name = "unknown"
                    try:
                        raw = _Class.model_validate(item)
                        name = f"{raw.subject} {raw.catalogNbr}"[:30]
                        course = _course(raw)
                        if course and course.course_id in courses:
                            raise ValueError("The course is listed twice.")
                    except ValueError as exc:
                        invalid += 1
                        skipped.append(SkippedCourse(course=name, reason=_problem(exc)[:500]))
                        continue
                    if course is None:
                        skipped.append(SkippedCourse(course=name, reason="no section in Ithaca"))
                    else:
                        courses[course.course_id] = course
        if invalid > total * MAX_INVALID_SHARE:
            raise SourceError(
                f"{invalid} of {total} courses were invalid, so the catalog format may have "
                f"changed. First problem: {next(s for s in skipped if 'invalid' in s.reason)}"
            )
        if not courses:
            raise SourceError("No course has a section in Ithaca.")
        return CatalogExport(
            term=term,
            source=URL,
            fetched_at=datetime.now(UTC),
            courses=[courses[c] for c in sorted(courses)],
            skipped=skipped,
        )

    def _classes(self, client: httpx.Client, term: str, subject: str) -> list[Any]:
        body = self._get(client, {"roster": term, "subject": subject})
        try:
            classes = _Response.model_validate_json(body).data.classes
        except ValidationError as exc:
            raise SourceError(f"The catalog's answer for {subject} was malformed.") from exc
        if not classes:
            raise SourceError(f"The catalog has no {subject} courses for {term}.")
        return classes

    def _get(self, client: httpx.Client, params: dict[str, str]) -> bytes:
        for attempt in range(1, TRIES + 1):
            try:
                with client.stream("GET", URL, params=params) as response:
                    if response.status_code < 500:
                        if response.status_code != 200:
                            raise SourceError(
                                f"The catalog refused {params['subject']} for {params['roster']} "
                                f"(status {response.status_code})."
                            )
                        return self._read(response)
                    problem = f"status {response.status_code}"
            except httpx.TransportError as exc:
                problem = type(exc).__name__
            if attempt < TRIES:
                self._sleep(PAUSE_S * attempt)
        raise SourceError(f"The catalog did not answer after {TRIES} tries ({problem}).")

    @staticmethod
    def _read(response: httpx.Response) -> bytes:
        body = bytearray()
        for part in response.iter_bytes():
            body += part
            if len(body) > MAX_BYTES:
                raise SourceError("The catalog's answer is too large.")
        return bytes(body)


class _Data(BaseModel):
    classes: list[dict[str, Any]] = Field(max_length=5000)


class _Response(BaseModel):
    data: _Data
