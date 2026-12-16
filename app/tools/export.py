"""export_ics (T-7): confirmed deadlines as a calendar file (FR-DL-06)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from icalendar import Calendar, Event

from app.db import documents_repo, events_repo
from app.models.agent import AgentContext, ToolInput
from app.models.events import CandidateEvent, EventStatus, IcsFile, NothingToExport
from app.models.materials import Chunk
from app.tools.dates import NEW_YORK

FILENAME = "coursepilot-deadlines.ics"


class ExportIcsInput(ToolInput):
    """No arguments: which events to export comes from the session (AD-12)."""


def source_line(chunk: Chunk) -> str:
    """'cs3780-syllabus.pdf, Schedule, p. 5'"""
    return ", ".join(part for part in (chunk.document, chunk.heading, f"p. {chunk.pages}") if part)


def _entry(event: CandidateEvent, source: Chunk | None, now: datetime) -> Event:
    entry = Event()
    entry.add("uid", f"{event.event_id}@coursepilot")
    entry.add("dtstamp", now)
    entry.add("summary", f"{event.course_id}: {event.assignment}")
    due = event.interpreted
    if isinstance(due, datetime):  # a point in time, so it has no end (BR-41)
        entry.add("dtstart", due.astimezone(NEW_YORK))
    elif due:
        entry.add("dtstart", due)
        entry.add("dtend", due + timedelta(days=1))
    if source is None:
        note = f"\nNote: {event.note}" if event.note else ""
        entry.add("description", f"Added in CoursePilot by you.{note}")
    else:
        entry.add("description", f'Due: "{event.original_wording}"\nSource: {source_line(source)}')
    return entry


def build(session_id: str, course_ids: list[str]) -> IcsFile | NothingToExport:
    """An .ics file of the session's confirmed events for these courses."""
    events = [
        e
        for e in events_repo.for_courses(session_id, course_ids)
        if e.status is EventStatus.CONFIRMED and e.interpreted
    ]
    if not events:
        return NothingToExport()
    sources = documents_repo.chunks_by_id(
        session_id, {e.source_chunk_id for e in events if e.source_chunk_id}
    )
    calendar = Calendar()
    calendar.add("prodid", "-//CoursePilot//EN")
    calendar.add("version", "2.0")
    now = datetime.now(UTC)
    for event in events:
        source = sources[event.source_chunk_id] if event.source_chunk_id else None
        calendar.add_component(_entry(event, source, now))
    calendar.add_missing_timezones()
    return IcsFile(filename=FILENAME, content=calendar.to_ical(), event_count=len(events))


def export_ics(args: ExportIcsInput, ctx: AgentContext) -> IcsFile | NothingToExport:
    return build(ctx.session_id, ctx.active_course_ids)
