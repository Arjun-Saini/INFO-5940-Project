"""The Deadline review (FR-DL-04): the rows, and what the student can do with them.

The caller checks ownership first. Every change to an event is audited by `events_repo`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from app.db import derived_repo, documents_repo, events_repo
from app.db.events_repo import Change, StaleEventError
from app.models.agent import ToolFailure
from app.models.events import CandidateEvent, EventEdit, EventStatus, ReviewRow
from app.models.materials import Chunk, Citation
from app.tools import dates, deadlines
from app.tools.dates import NEW_YORK
from app.tools.deadlines import Rivals

MAX_OVERRIDE_DAYS = 120

NEEDS_DATE = "Enter a date before confirming."
NEEDS_PICK = "Two documents give different dates. Pick one before confirming."
NOTHING_TO_PICK = "This deadline has no conflict to settle."
STALE = "This deadline has changed. Reload the review and try again."
FAR_FROM_TERM = "That date is too far from the start of the term."
NOT_REMOVED = "This deadline isn't removed."
ALREADY_REMOVED = "This deadline is already removed."


def _source(chunk: Chunk) -> Citation:
    return Citation(
        label="",
        chunk_id=chunk.chunk_id,
        document=chunk.document,
        section=chunk.heading,
        pages=chunk.pages,
        text=chunk.text,
    )


def _rows(
    session_id: str, shown: Sequence[CandidateEvent], course: Sequence[CandidateEvent]
) -> list[ReviewRow]:
    """Rows for some of a course's events. The others are needed to find conflicts."""
    rivals = Rivals(course)
    chunks = documents_repo.chunks_by_id(
        session_id, {e.source_chunk_id for e in shown if e.source_chunk_id}
    )
    rows = []
    for event in shown:
        against = rivals.to_settle(event)
        is_confirmed = event.status is EventStatus.CONFIRMED
        rows.append(
            ReviewRow(
                event=event,
                source=_source(chunks[event.source_chunk_id]) if event.source_chunk_id else None,
                needs_attention=bool(against)
                or event.status in (EventStatus.CONFLICT, EventStatus.TBD)
                or (event.anchor_source == "derived" and not is_confirmed),
                conflicts_with=[e.event_id for e in against],
            )
        )
    return rows


def document_rows(session_id: str, document_id: str, course_id: str) -> list[ReviewRow]:
    course = events_repo.for_courses(session_id, [course_id])
    return _rows(session_id, [e for e in course if e.document_id == document_id], course)


def _save(session_id: str, changes: Sequence[Change], delete: Sequence[str] = ()) -> None:
    try:
        events_repo.save(session_id, changes, delete)
    except StaleEventError as exc:
        raise ToolFailure("missing_info", STALE) from exc


def _edited(event: CandidateEvent, value: datetime | date) -> CandidateEvent:
    """The student's own date, which no week-one date can move (G6)."""
    if isinstance(value, datetime):
        value = value.astimezone(NEW_YORK)
    in_conflict = event.status is EventStatus.CONFLICT
    if event.is_students:  # their own deadline: their date needs no review
        status = EventStatus.CONFIRMED
    else:
        status = EventStatus.CONFLICT if in_conflict else EventStatus.AWAITING_REVIEW
    return event.model_copy(
        update={
            "interpreted": value,
            "all_day": not isinstance(value, datetime),
            "anchor_source": None,
            "status": status,
        }
    )


def _after_edit(
    course: Sequence[CandidateEvent], event: CandidateEvent, value: datetime | date
) -> list[CandidateEvent]:
    """The course's events after an edit. A conflict stays until the student picks (BR-34)."""
    edited = [_edited(e, value) if e.event_id == event.event_id else e for e in course]
    return [
        before if before.status is EventStatus.CONFLICT else after
        for before, after in zip(edited, deadlines.with_conflicts(edited), strict=True)
    ]


def _removed(event: CandidateEvent, source: Chunk) -> dict[str, Any]:
    """What the audit record keeps of a row that lost (BR-35)."""
    due = event.interpreted
    return {
        "document": source.document,
        "section": source.heading,
        "pages": source.pages,
        "wording": event.original_wording,
        "interpreted": due.isoformat() if due else None,
        "status": event.status,
    }


def _pick(session_id: str, event: CandidateEvent, course: Sequence[CandidateEvent]) -> None:
    losers = Rivals(course).to_settle(event)
    if not losers and event.status is not EventStatus.CONFLICT:
        raise ToolFailure("missing_info", NOTHING_TO_PICK)
    is_confirmed = event.status is EventStatus.CONFIRMED
    kept = (
        event if is_confirmed else event.model_copy(update={"status": EventStatus.AWAITING_REVIEW})
    )
    # Rivals are syllabus deadlines only, so each has a source.
    ids = {e.source_chunk_id for e in losers if e.source_chunk_id}
    chunks = documents_repo.chunks_by_id(session_id, ids)
    note = {"picked_over": [_removed(e, chunks[e.source_chunk_id or ""]) for e in losers]}
    _save(session_id, [Change(event, kept, note)], [e.event_id for e in losers])


def update(session_id: str, event: CandidateEvent, edit: EventEdit) -> ReviewRow:
    """Edit, confirm or pick one event (BR-34)."""
    course = events_repo.for_courses(session_id, [event.course_id])
    if edit.interpreted is not None:
        after = _after_edit(course, event, edit.interpreted)
        _save(session_id, deadlines.changed(course, after))
    elif edit.action == "pick":
        _pick(session_id, event, course)
    elif event.interpreted is None:
        raise ToolFailure("missing_info", NEEDS_DATE)
    elif event.status is EventStatus.CONFLICT:
        raise ToolFailure("missing_info", NEEDS_PICK)
    elif event.status is not EventStatus.CONFIRMED:
        confirmed = event.model_copy(update={"status": EventStatus.CONFIRMED})
        _save(session_id, [Change(event, confirmed)])

    course = events_repo.for_courses(session_id, [event.course_id])
    (row,) = _rows(session_id, [e for e in course if e.event_id == event.event_id], course)
    return row


def override_anchor(session_id: str, course_id: str, anchor: date) -> list[ReviewRow]:
    """Set a course's week-one date. Dates computed from the old one move with it, unless the
    student confirmed them (BR-37)."""
    term = derived_repo.get_term()
    if term and abs((anchor - term.anchor).days) > MAX_OVERRIDE_DAYS:
        raise ToolFailure("missing_info", FAR_FROM_TERM)
    chosen = dates.choose_anchor(anchor, term)
    course = events_repo.for_courses(session_id, [course_id])
    moved = [
        deadlines.interpret(e, chosen)
        if e.status is not EventStatus.CONFIRMED and (e.anchor_source or e.interpreted is None)
        else e
        for e in course
    ]
    after = deadlines.with_conflicts(moved)
    try:
        events_repo.set_override(session_id, course_id, anchor, deadlines.changed(course, after))
    except StaleEventError as exc:
        raise ToolFailure("missing_info", STALE) from exc
    return _rows(session_id, after, after)


# --- The student's own deadlines, and removing and restoring -----------------------------------


def add(
    session_id: str, course_id: str, name: str, value: datetime | date, note: str = ""
) -> ReviewRow:
    """A deadline the student adds by hand, confirmed: it is their own word (no source)."""
    if isinstance(value, datetime):
        value = value.astimezone(NEW_YORK)
    event = CandidateEvent(
        event_id=f"student-{uuid.uuid4().hex[:12]}-e1",
        course_id=course_id,
        assignment=name,
        original_wording=name,
        interpreted=value,
        all_day=not isinstance(value, datetime),
        status=EventStatus.CONFIRMED,
        origin="student",
        note=note,
    )
    events_repo.insert(session_id, event)
    return ReviewRow(event=event, source=None, needs_attention=False)


def own_rows(session_id: str, course_ids: Sequence[str]) -> list[ReviewRow]:
    """The deadlines the student added, soonest first."""
    events = [e for e in events_repo.for_courses(session_id, course_ids) if e.is_students]
    events.sort(key=_when)
    return [ReviewRow(event=e, source=None, needs_attention=False) for e in events]


def remove(session_id: str, event: CandidateEvent, reason: str = "") -> None:
    """Take a deadline off, for example when the instructor drops it. It is kept, marked removed,
    so that it can be restored, and the rest of the course is checked for conflicts again."""
    if event.status is EventStatus.REMOVED:
        raise ToolFailure("missing_info", ALREADY_REMOVED)
    course = events_repo.for_courses(session_id, [event.course_id])
    removed = event.model_copy(update={"status": EventStatus.REMOVED})
    rest = [e for e in course if e.event_id != event.event_id]
    note = {"removed_because": reason} if reason else {}
    _save(
        session_id,
        [Change(event, removed, note), *deadlines.changed(rest, _settled(rest))],
    )


def restore(session_id: str, event: CandidateEvent) -> None:
    """Put a removed deadline back, to be reviewed again (the student's own ones confirmed)."""
    if event.status is not EventStatus.REMOVED:
        raise ToolFailure("missing_info", NOT_REMOVED)
    if event.is_students:
        status = EventStatus.CONFIRMED
    else:
        status = EventStatus.TBD if event.interpreted is None else EventStatus.AWAITING_REVIEW
    back = event.model_copy(update={"status": status})
    course = [*events_repo.for_courses(session_id, [event.course_id]), back]
    after = _settled(course)
    changes = [Change(event, after[-1]), *deadlines.changed(course[:-1], after[:-1])]
    _save(session_id, changes)


def removed(session_id: str, course_ids: Sequence[str]) -> list[CandidateEvent]:
    return events_repo.removed_for_courses(session_id, course_ids)


def _settled(course: Sequence[CandidateEvent]) -> list[CandidateEvent]:
    """Conflict marks worked out again, leaving undated rows as they are."""
    return deadlines.with_conflicts(list(course))


def _when(event: CandidateEvent) -> tuple[int, datetime]:
    """Soonest first; a deadline without a date last."""
    value = event.interpreted
    if value is None:
        return 1, datetime.max.replace(tzinfo=NEW_YORK)
    if isinstance(value, datetime):
        return 0, value.astimezone(NEW_YORK)
    return 0, datetime.combine(value, datetime.max.time(), NEW_YORK)
