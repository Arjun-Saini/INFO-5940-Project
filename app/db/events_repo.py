"""Deadlines, their audit records, and week-one overrides. Every query is limited to one session."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from app.db.connection import Connection, get_conn
from app.models.events import CandidateEvent, EventAudit

_NEW_YORK = ZoneInfo("America/New_York")

_EVENT = """
SELECT event_id, document_id, course_id, assignment, original_wording, due_date, due_at, all_day,
       source_chunk_id, status, anchor_source, origin, note
FROM events
WHERE session_id = %(session)s
"""


class StaleEventError(Exception):
    """The event changed after it was read."""


@dataclass(frozen=True)
class Change:
    """One event before and after. `note` is added to the audit record."""

    before: CandidateEvent
    after: CandidateEvent
    note: dict[str, Any] = field(default_factory=dict)


def _read(row: dict[str, Any]) -> CandidateEvent:
    due_at, due_date = row.pop("due_at"), row.pop("due_date")
    return CandidateEvent(interpreted=due_at.astimezone(_NEW_YORK) if due_at else due_date, **row)


def _due(event: CandidateEvent) -> tuple[date | None, datetime | None]:
    """The due_date and due_at columns."""
    value = event.interpreted
    return (None, value) if isinstance(value, datetime) else (value, None)


def _events(query: str, params: dict[str, Any]) -> list[CandidateEvent]:
    with get_conn() as conn:
        found = [_read(row) for row in conn.execute(query, params)]
    return sorted(found, key=_reading_order)


def _reading_order(event: CandidateEvent) -> tuple[str, int]:
    document, _, number = event.event_id.rpartition("-e")
    return document, int(number) if number.isdigit() else 0


def get(session_id: str, event_id: str) -> CandidateEvent | None:
    found = _events(_EVENT + "AND event_id = %(event)s", {"session": session_id, "event": event_id})
    return found[0] if found else None


def for_courses(session_id: str, course_ids: Sequence[str]) -> list[CandidateEvent]:
    """The courses' deadlines, without the ones the student removed."""
    return _events(
        _EVENT + "AND course_id = ANY(%(courses)s) AND status <> 'removed'",
        {"session": session_id, "courses": list(course_ids)},
    )


def removed_for_courses(session_id: str, course_ids: Sequence[str]) -> list[CandidateEvent]:
    return _events(
        _EVENT + "AND course_id = ANY(%(courses)s) AND status = 'removed'",
        {"session": session_id, "courses": list(course_ids)},
    )


def insert(session_id: str, event: CandidateEvent) -> None:
    """A deadline the student added, with an audit record of its creation."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO events (event_id, session_id, document_id, course_id, assignment, "
            "original_wording, due_date, due_at, all_day, source_chunk_id, status, "
            "anchor_source, origin, note) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                event.event_id, session_id, event.document_id, event.course_id, event.assignment,
                event.original_wording, *_due(event), event.all_day, event.source_chunk_id,
                event.status, event.anchor_source, event.origin, event.note,
            ),
        )  # fmt: skip
        conn.execute(
            "INSERT INTO event_audit (event_id, before, after) VALUES (%s, %s, %s)",
            (event.event_id, Jsonb({}), Jsonb(_audited(event) | {"added_by": "student"})),
        )


def _audited(event: CandidateEvent) -> dict[str, Any]:
    return event.model_dump(
        mode="json", include={"interpreted", "all_day", "status", "anchor_source"}
    )


def _apply(conn: Connection, session_id: str, changes: Iterable[Change]) -> None:
    """Each update also writes its audit record (FR-DL-07)."""
    for change in changes:
        before, after = change.before, change.after
        updated = conn.execute(
            "UPDATE events SET due_date = %s, due_at = %s, all_day = %s, status = %s, "
            "anchor_source = %s WHERE session_id = %s AND event_id = %s AND status = %s "
            "AND due_date IS NOT DISTINCT FROM %s AND due_at IS NOT DISTINCT FROM %s",
            (
                *_due(after), after.all_day, after.status, after.anchor_source,
                session_id, before.event_id, before.status, *_due(before),
            ),
        ).rowcount  # fmt: skip
        if updated != 1:
            raise StaleEventError(before.event_id)
        conn.execute(
            "INSERT INTO event_audit (event_id, before, after) VALUES (%s, %s, %s)",
            (before.event_id, Jsonb(_audited(before)), Jsonb(_audited(after) | change.note)),
        )


def save(session_id: str, changes: Iterable[Change], delete: Iterable[str] = ()) -> None:
    """All of it, or nothing."""
    with get_conn() as conn:
        _apply(conn, session_id, changes)
        conn.execute(
            "DELETE FROM events WHERE session_id = %s AND event_id = ANY(%s)",
            (session_id, list(delete)),
        )


def store_extraction(
    session_id: str,
    document_id: str,
    events: Sequence[CandidateEvent],
    changes: Iterable[Change],
) -> bool:
    """Save what was found and mark the document as done, even if nothing was found (BR-29).
    False, with nothing saved, if another request finished first."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT deadlines_extracted_at FROM documents "
            "WHERE session_id = %s AND document_id = %s FOR UPDATE",
            (session_id, document_id),
        ).fetchone()
        if row is None or row["deadlines_extracted_at"]:
            return False
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO events (event_id, session_id, document_id, course_id, assignment, "
                "original_wording, due_date, due_at, all_day, source_chunk_id, status, "
                "anchor_source) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        e.event_id, session_id, document_id, e.course_id, e.assignment,
                        e.original_wording, *_due(e), e.all_day, e.source_chunk_id, e.status,
                        e.anchor_source,
                    )
                    for e in events
                ],
            )  # fmt: skip
        _apply(conn, session_id, changes)
        conn.execute(
            "UPDATE documents SET deadlines_extracted_at = now() WHERE document_id = %s",
            (document_id,),
        )
    return True


def audit(session_id: str, event_id: str) -> list[EventAudit]:
    """An event's changes, oldest first."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT a.id, a.event_id, a.at, a.before, a.after FROM event_audit a "
            "JOIN events e USING (event_id) WHERE e.session_id = %s AND a.event_id = %s "
            "ORDER BY a.id",
            (session_id, event_id),
        ).fetchall()
    return [EventAudit.model_validate(row) for row in rows]


def get_override(session_id: str, course_id: str) -> date | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT anchor FROM anchor_overrides WHERE session_id = %s AND course_id = %s",
            (session_id, course_id),
        ).fetchone()
    return row["anchor"] if row else None


def set_override(session_id: str, course_id: str, anchor: date, changes: Iterable[Change]) -> None:
    """Save the override with the dates that move because of it, or neither."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO anchor_overrides (session_id, course_id, anchor) VALUES (%s, %s, %s) "
            "ON CONFLICT (session_id, course_id) "
            "DO UPDATE SET anchor = excluded.anchor, set_at = now()",
            (session_id, course_id, anchor),
        )
        _apply(conn, session_id, changes)
